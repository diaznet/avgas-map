"""Tests for pipeline orchestration (offline: dry-run + injected gh/local)."""

from __future__ import annotations

import json
from datetime import date

import pytest

from avgasmap import schema
from avgasmap.pipeline import RunConfig, run
from avgasmap.publish import Release
from tests.test_publish import MockGitHub


def test_default_run_has_distinct_sources_and_filters_jet_only(tmp_path):
    codes = ["lf", "eb", "el", "ls", "li", "le", "ed", "lo"]
    cfg = RunConfig(cycle="2612", local=True, dry_run=True,
                    workspace=str(tmp_path), web_data_dir=str(tmp_path))
    out = run(cfg)
    assert out.status == "local"
    dataset = json.loads((tmp_path / "dataset-2612.geojson").read_text())
    schema.validate_dataset(dataset)
    assert set(dataset["metadata"]["attribution"]["fuel"]) == {c.upper() for c in codes}
    assert {f["properties"]["country"] for f in dataset["features"]} == {c.upper() for c in codes}
    assert "LEYY" in out.report_data.jet_only
    assert out.report_data.provider_counts["le"]["joined"] == 1


def test_no_subset_publication_or_unknown_country():
    gh = MockGitHub()
    for countries in (["lf"], ["lf", "le"], ["eb"], ["ed"], ["lo"]):
        assert run(RunConfig(cycle="2612", countries=countries), gh=gh).status == "failed"
    assert not gh.uploads
    assert run(RunConfig(cycle="2612", countries=["et"], local=True)).status == "failed"


def test_future_chart_cannot_enter_local_preview(tmp_path, monkeypatch):
    from avgasmap import pipeline
    from tests.helpers import valid_record

    records = {"LEXX": valid_record(icao="LEXX", effective_from="2027-01-01")}
    monkeypatch.setattr(pipeline, "_collect_records_live", lambda *a, **kw: (records, [], []))
    out = run(RunConfig(cycle="2612", countries=["le"], local=True,
                        workspace=str(tmp_path), web_data_dir=str(tmp_path)))
    assert out.status == "failed" and "not yet effective" in out.report_md
    assert not (tmp_path / "index.json").exists()


def test_dated_local_reparse_accepts_only_effective_in_cycle_amendments(tmp_path, monkeypatch):
    from avgasmap import pipeline
    from avgasmap.coordinates import Coordinate
    from tests.helpers import valid_record

    def collect(*args, **kwargs):
        return {"LOXX": valid_record(icao="LOXX", effective_from="2026-11-27")}, [], []

    monkeypatch.setattr(pipeline, "_collect_records_live", collect)
    monkeypatch.setattr(pipeline, "_fetch_index_live", lambda code: {"LOXX": Coordinate(15, 47, "Test")})
    cfg = RunConfig(cycle="2612", countries=["lo"], local=True, reparse_only=True,
                    workspace=str(tmp_path), web_data_dir=str(tmp_path))
    today = date(2026, 12, 23)
    for cutoff in (None, date(2026, 11, 26)):
        cfg.as_of = cutoff
        assert "not yet effective" in run(cfg, today=today).report_md
    cfg.as_of = date(2026, 11, 27)
    out = run(cfg, today=today)
    assert out.status == "local"
    entry = out.manifest["cycles"][0]
    assert entry["effective_date"] == "2026-11-26" and entry["local_cutoff"] == "2026-11-27"
    assert "2026-11-27" in out.report_md


@pytest.mark.parametrize("cutoff,today,local", [
    (date(2026, 11, 25), date(2026, 12, 23), True),
    (date(2026, 12, 24), date(2026, 12, 25), True),
    (date(2026, 12, 23), date(2026, 12, 22), True),
    (date(2026, 12, 23), date(2026, 12, 23), False),
])
def test_chart_cutoff_cannot_cross_cycle_today_or_publication_boundary(cutoff, today, local):
    cfg = RunConfig(cycle="2612", as_of=cutoff, reparse_only=True, local=local)
    out = run(cfg, today=today)
    assert out.status == "failed" and "--as-of" in out.detail


def test_live_does_not_reuse_stale_workspace_chart(tmp_path, monkeypatch):
    from avgasmap import pipeline, providers, retrieval

    providers.ensure_loaded()
    path = tmp_path / "pdf" / "le"
    path.mkdir(parents=True)
    (path / "LEXX.pdf").touch()
    monkeypatch.setattr(retrieval, "retrieve", lambda *args: [retrieval.RetrievalResult("LEXX", "no-pdf")])
    assert pipeline._collect_records_live("le", str(tmp_path)) == ({}, ["LEXX"], [])


def test_local_copy_uses_only_selected_country_and_exact_pdf(tmp_path, monkeypatch):
    from avgasmap import pipeline, providers, retrieval
    from tests.fixtures import ad2

    providers.ensure_loaded()
    tree = tmp_path / "webdav" / "Spain"
    for code in ("LEXX", "LEYY", "GCXX"):
        folder = tree / f"{code} - Example" / "Airport"
        folder.mkdir(parents=True)
        (folder / f"AD 2 {code} ADC.pdf").touch()
    chart = tree / "LEXX - Example" / "Airport" / "AD 2 LEXX.pdf"
    chart.touch()
    parser = providers.get_parser("le")
    monkeypatch.setattr(retrieval, "retrieve", lambda *a: pytest.fail("remote retrieval"))

    def parse(icao, path, md_dump_dir=""):
        assert path == str(chart)
        return parser.parse_text(icao, ad2(icao, "100LL"))

    monkeypatch.setattr(parser, "parse", parse)
    collect = pipeline._collect_records_live
    assert collect("le", str(tmp_path), reparse_only=True) == ({}, [], [])
    recs, missing, errors = collect("le", str(tmp_path), reparse_only=True, local_copy=True,
                                    cycle_start=date(2026, 11, 26))
    assert list(recs) == ["LEXX"] and missing == ["LEYY"] and not errors
    assert recs["LEXX"]["source_document"]["url"].endswith(
        "/Spain/LEXX%20-%20Example/Airport/AD%202%20LEXX.pdf")
    (tmp_path / "pdf" / "le").mkdir(parents=True)
    assert collect("le", str(tmp_path), reparse_only=True, local_copy=True) == ({}, [], [])


def test_country_loss_cannot_hide_behind_overall_growth(tmp_path, monkeypatch):
    from avgasmap import pipeline, providers
    from avgasmap.coordinates import Coordinate
    from tests.helpers import valid_dataset, valid_feature, valid_record

    baseline = valid_dataset([valid_feature(), valid_feature(icao="EBXX", country="EB")])
    gh = MockGitHub({"airac-2612": json.dumps(baseline).encode()})
    monkeypatch.setattr(providers, "enabled_parsers", lambda: {"lf": providers.get_parser("lf")})
    records = {i: valid_record(icao=i) for i in ("LFAV", "LFOH", "LFXX")}
    monkeypatch.setattr(pipeline, "_collect_records_live", lambda *a, **kw: (records, [], []))
    monkeypatch.setattr(pipeline, "_fetch_index_live", lambda code: {
        i: Coordinate(2, 48, i) for i in records
    })
    cfg = RunConfig(cycle="2612", floor=1, workspace=str(tmp_path), override_guard=True)
    out = run(cfg, gh=gh)
    assert out.status == "failed" and "EB" in out.detail and not gh.uploads
    broken = MockGitHub({"airac-2612": b"not a dataset"})
    out = run(cfg, gh=broken)
    assert out.status == "failed" and "baseline" in out.detail and not broken.uploads


def test_dry_run_builds_valid_dataset_without_publish(tmp_path):
    cfg = RunConfig(cycle="2609", dry_run=True, workspace=str(tmp_path))
    out = run(cfg)
    assert out.status == "skipped"
    assert "dry-run" in out.detail
    assert out.feature_count > 0
    # Report written to workspace.
    assert (tmp_path / "report.md").is_file()


def test_dry_run_report_lists_unparseable_and_nil(tmp_path):
    cfg = RunConfig(cycle="2609", dry_run=True, workspace=str(tmp_path))
    out = run(cfg)
    rd = out.report_data
    # Fixtures include LFRJ (unknown) and LFNL (nil).
    assert "LFRJ" in rd.unparseable
    assert "LFNL" in rd.no_fuel


def test_skips_when_not_airac_date():
    # No cycle forced, and a non-AIRAC 'today'.
    cfg = RunConfig(dry_run=True)
    out = run(cfg, today=date(2025, 5, 16))  # day after 2505 effective
    assert out.status == "skipped"
    assert "AIRAC" in out.detail


def test_local_writes_web_data(tmp_path):
    web_data = tmp_path / "web" / "data"
    cfg = RunConfig(cycle="2609", dry_run=True, local=True,
                    workspace=str(tmp_path / "ws"), web_data_dir=str(web_data),
                    floor=1)
    out = run(cfg)
    assert out.status == "local"
    manifest = json.loads((web_data / "index.json").read_text(encoding="utf-8"))
    assert manifest["latest"] == "2609"
    dataset_file = web_data / manifest["cycles"][0]["url"]
    assert dataset_file.is_file()
    schema.validate_dataset(json.loads(dataset_file.read_text(encoding="utf-8")))


def test_guard_failure_aborts_publish(tmp_path):
    # Force a high floor so the small fixture dataset fails the guard.
    cfg = RunConfig(cycle="2609", dry_run=True, workspace=str(tmp_path), floor=9999)
    out = run(cfg)
    assert out.status == "failed"
    assert out.report_data.guard_ok is False


def test_publish_path_with_mock_github(tmp_path, monkeypatch):
    """Non-dry run with live-source functions monkeypatched to fixtures, and an
    injected mock GitHub client, exercises the publish + manifest path offline."""
    from avgasmap import pipeline, providers
    from avgasmap.coordinates import Coordinate
    from tests.fixtures import CHARTS

    def collect(code, ws, **kwargs):
        parser = providers.get_parser(code)
        texts = CHARTS[code]
        if code == "el":
            texts = {i: f"AD 2.PVT-{i}-1\nSections intentionally left blank: AD-2.3, AD-2.4, AD-2.5"
                     for i in ("ELNT", "ELUS")}
        recs = {i: parser.parse_text(i, text) for i, text in texts.items()}
        if code == "lo":
            recs["LOXX"]["effective_from"] = "2026-11-27"
        return recs, [], []

    monkeypatch.setattr(pipeline, "_collect_records_live", collect)
    monkeypatch.setattr(pipeline, "_fetch_index_live", lambda code: {
        i: Coordinate(lon=2.0, lat=48.0, name=i) for i in CHARTS[code]
    })

    # A prior published cycle exists too, so we exercise materializing history.
    from tests.helpers import valid_dataset
    gh = MockGitHub(existing={"airac-2605": json.dumps(valid_dataset()).encode()})
    web_data = tmp_path / "web" / "data"
    cfg = RunConfig(cycle="2612", workspace=str(tmp_path),
                    web_data_dir=str(web_data), floor=1)
    out = run(cfg, gh=gh, today=date(2026, 12, 23))

    assert out.status == "published"
    assert out.cycle == "2612"
    assert "airac-2612" in gh.uploads
    assert out.manifest["latest"] == "2612"
    assert out.report_data.provider_counts["el"]["joined"] == 0
    # The published asset is a schema-valid dataset.
    published = json.loads(gh._assets["airac-2612"].decode())
    schema.validate_dataset(published)
    assert published["metadata"]["chart_cutoff"] == "2026-12-23"
    assert set(published["metadata"]["countries"]) == {"LF", "EB", "ED", "LE", "LI", "LO", "LS"}
    for feature in published["features"]:
        props = feature["properties"]
        assert bool(props["source_text"]) == (props["country"] == "LF")
        assert props["source"] and props["avgas_grades"]

    # Datasets are materialized into web/data/ for same-origin serving, for the
    # current cycle AND every retained prior cycle (downloaded server-side).
    assert (web_data / "dataset-2612.geojson").is_file()
    assert (web_data / "dataset-2605.geojson").is_file()
    # The site manifest lives in web/data/ with RELATIVE urls.
    site_manifest = json.loads((web_data / "index.json").read_text(encoding="utf-8"))
    assert {entry["cycle"]: entry["schema_version"] for entry in site_manifest["cycles"]} == {
        "2612": schema.SCHEMA_VERSION, "2605": 1,
    }
    for c in site_manifest["cycles"]:
        assert "://" not in c["url"] and c["url"] == f"dataset-{c['cycle']}.geojson"


def test_guard_failure_does_not_publish(tmp_path, monkeypatch):
    from avgasmap import pipeline, providers
    from avgasmap.coordinates import Coordinate
    from avgasmap.providers.lf import LfParser
    from tests.fixtures.lf.cases import CASES

    parser = LfParser()
    monkeypatch.setattr(providers, "enabled_parsers", lambda: {"lf": parser})
    recs = {icao: parser.parse_markdown(icao, c["markdown"]) for icao, c in CASES.items()}
    idx = {icao: Coordinate(lon=2.0, lat=48.0, name=icao) for icao in recs}
    monkeypatch.setattr(pipeline, "_collect_records_live",
                        lambda code, ws, **kwargs: (recs, [], []))
    monkeypatch.setattr(pipeline, "_fetch_index_live", lambda code: idx)

    gh = MockGitHub()
    cfg = RunConfig(cycle="2609", countries=["lf"], workspace=str(tmp_path), floor=9999)
    out = run(cfg, gh=gh)
    assert out.status == "failed"
    assert "floor" in out.detail
    assert gh.uploads == []  # nothing published on guard failure


# --- fail-fast dependency check ---------------------------------------------

class _BrokenDepParser:
    """A provider whose chart-conversion dependency is missing/broken."""

    code = "zz"
    icao_pattern = r"^ZZ[A-Z]{2}$"
    openaip_iso = ["zz"]

    def check_dependencies(self) -> None:
        raise RuntimeError("cannot import frobnicator: no such module")

    def chart_paths(self, country_dir):  # pragma: no cover - never reached
        return {}

    def parse(self, icao, chart_path, md_dump_dir=""):  # pragma: no cover
        raise AssertionError("parse must not run when the dep check fails")


def _with_provider(parser):
    """Register a provider for the duration of a test, then clean up."""
    from avgasmap import providers
    providers.ensure_loaded()
    providers.register(parser)
    return providers


def test_live_run_aborts_when_dependency_missing(tmp_path):
    providers = _with_provider(_BrokenDepParser())
    try:
        cfg = RunConfig(cycle="2609", countries=["zz"], local=True,
                        workspace=str(tmp_path), floor=1)
        out = run(cfg)  # live (not dry-run) -> dependency check runs first
        assert out.status == "failed"
        assert "frobnicator" in out.detail  # names the failing dependency
        # Aborted before any workspace/retrieval work.
        assert not (tmp_path / "pdf").exists()
    finally:
        providers._REGISTRY.pop("zz", None)


def test_dry_run_skips_dependency_check(tmp_path):
    # Dry-run uses fixtures (no PDF conversion), so the broken dep check must NOT
    # run. (zz has no fixtures, so the run still ends 'skipped'/guard-related,
    # but never because of the dependency probe.)
    providers = _with_provider(_BrokenDepParser())
    try:
        cfg = RunConfig(cycle="2609", countries=["zz"], dry_run=True,
                        workspace=str(tmp_path), floor=1)
        out = run(cfg)
        assert "frobnicator" not in out.detail  # dep check was not invoked
    finally:
        providers._REGISTRY.pop("zz", None)


# --- --reparse-only ---------------------------------------------------------

def test_reparse_only_skips_retrieval(tmp_path, monkeypatch):
    from avgasmap import pipeline, retrieval
    import avgasmap.providers.lf as lf_pkg
    from tests.fixtures.lf.cases import CASES

    # Lay down a chart file so chart_paths finds it; retrieval must NOT run.
    pdf_dir = tmp_path / "pdf" / "lf"
    pdf_dir.mkdir(parents=True)
    (pdf_dir / "LFAV.pdf").write_bytes(b"%PDF-fake")

    def _boom(*a, **k):
        raise AssertionError("retrieval must be skipped in reparse-only mode")
    monkeypatch.setattr(retrieval, "retrieve", _boom)
    monkeypatch.setattr(lf_pkg, "_pdf_to_markdown", lambda path: (CASES["LFAV"]["markdown"], None, ""))

    recs, no_pdf, errs = pipeline._collect_records_live(
        "lf", str(tmp_path), reparse_only=True
    )
    assert "LFAV" in recs
    assert recs["LFAV"]["fuel_state"] == "available"
    assert no_pdf == [] and errs == []


def test_reparse_only_empty_workspace_is_surfaced(tmp_path, monkeypatch, caplog):
    from avgasmap import pipeline, retrieval
    monkeypatch.setattr(retrieval, "retrieve",
                        lambda *a, **k: (_ for _ in ()).throw(AssertionError("no retrieval")))
    # No pdf/lf directory at all -> no charts.
    with caplog.at_level("ERROR"):
        recs, no_pdf, errs = pipeline._collect_records_live(
            "lf", str(tmp_path), reparse_only=True
        )
    assert recs == {}
    assert any("no charts found" in r.message for r in caplog.records)


def test_cli_reparse_only_requires_workspace_and_rejects_dry_run():
    import run_pipeline
    with pytest.raises(SystemExit):
        run_pipeline.main(["--reparse-only"])  # no --workspace
    with pytest.raises(SystemExit):
        run_pipeline.main(["--reparse-only", "--workspace", ".", "--dry-run"])


def test_cli_writes_status_to_github_output(tmp_path, monkeypatch):
    # The CI workflow gates the Pages deploy on this status, so it must be
    # written to $GITHUB_OUTPUT. A non-published outcome must report as such.
    import run_pipeline
    from avgasmap import pipeline as pipeline_mod
    from avgasmap.pipeline import RunOutcome

    out_file = tmp_path / "gh_output"
    out_file.write_text("", encoding="utf-8")
    monkeypatch.setenv("GITHUB_OUTPUT", str(out_file))
    # run_pipeline.main does `from avgasmap.pipeline import run`, so patch it there.
    monkeypatch.setattr(pipeline_mod, "run",
                        lambda cfg: RunOutcome(status="skipped", cycle=None,
                                               detail="not an AIRAC date"))

    rc = run_pipeline.main(["--dry-run"])
    assert rc == 0  # skipped is not a failure
    assert "status=skipped" in out_file.read_text(encoding="utf-8")
