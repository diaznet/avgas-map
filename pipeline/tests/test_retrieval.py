"""Tests for shared autorouter WebDAV retrieval (mock client, no network)."""

from __future__ import annotations

import os
from datetime import date
from functools import partial

import pytest

from avgasmap import retrieval
from avgasmap.providers.lf import LfParser
from avgasmap.retrieval import MissingCredentialsError
from tests.helpers import valid_record

retrieve_france = partial(retrieval.retrieve, LfParser())


class MockWebDav:
    """In-memory WebDAV: a tree of folders/files and per-path download bytes."""

    def __init__(self, listings: dict[str, list[str]], files: dict[str, bytes],
                 fail_first: dict[str, int] | None = None):
        self._listings = listings
        self._files = files
        self._fail_first = dict(fail_first or {})
        self.download_calls: list[str] = []

    def list(self, remote_path: str) -> list[str]:
        if remote_path not in self._listings:
            raise FileNotFoundError(remote_path)
        return self._listings[remote_path]

    def download_to_bytes(self, remote_path: str) -> bytes:
        self.download_calls.append(remote_path)
        # Simulate transient failures for retry testing.
        if self._fail_first.get(remote_path, 0) > 0:
            self._fail_first[remote_path] -= 1
            raise ConnectionError("transient")
        return self._files[remote_path]


def _france_fixture() -> MockWebDav:
    listings = {
        "France": [
            "LFAV - Valenciennes Denain/",
            "LFOH - Le Havre/",
            "LF12 - ULM strip/",      # LF## -> skipped
            "HLLT - Tripoli/",         # non-French -> skipped
            ".hidden/",                # skipped
        ],
        "France/LFAV - Valenciennes Denain/VFR": ["AD 2 LFAV VAC.pdf", "other.pdf"],
        "France/LFOH - Le Havre/VFR": ["AD 2 LFOH VAC.pdf"],
    }
    files = {
        "France/LFAV - Valenciennes Denain/VFR/AD 2 LFAV VAC.pdf": b"%PDF-AV",
        "France/LFOH - Le Havre/VFR/AD 2 LFOH VAC.pdf": b"%PDF-OH",
    }
    return MockWebDav(listings, files)


def test_lists_only_french_lf_aerodromes():
    client = _france_fixture()
    folders = retrieval.list_aerodromes(client, LfParser())
    assert list(folders.values()) == ["LFAV - Valenciennes Denain", "LFOH - Le Havre"]


def test_finds_vac_pdf_prefers_vac_named():
    client = _france_fixture()
    p = retrieval.find_chart(client, LfParser(), "LFAV", "LFAV - Valenciennes Denain")
    assert p.endswith("AD 2 LFAV VAC.pdf")


def test_unrelated_pdf_is_not_a_vac():
    client = _france_fixture()
    client._listings["France/LFOH - Le Havre/VFR"] = ["AD 2 LFAV VAC.pdf", "other.pdf"]
    assert retrieval.find_chart(client, LfParser(), "LFOH", "LFOH - Le Havre") is None


def test_retrieve_downloads_to_icao_named_files(tmp_path):
    client = _france_fixture()
    results = retrieve_france(str(tmp_path), client=client, sleep=lambda s: None)
    by_icao = {r.icao: r for r in results}
    assert by_icao["LFAV"].outcome == "downloaded"
    assert by_icao["LFOH"].outcome == "downloaded"
    assert os.path.isfile(tmp_path / "LFAV.pdf")
    assert (tmp_path / "LFAV.pdf").read_bytes() == b"%PDF-AV"
    assert by_icao["LFAV"].remote_path == "France/LFAV - Valenciennes Denain/VFR/AD 2 LFAV VAC.pdf"


def test_document_reference_uses_original_name_and_not_local_path():
    remote = "Germany/EDXX - A & B #1/Airport/AD 2 EDXX.pdf"
    records = {"EDXX": valid_record(icao="EDXX", source_pages={"fuel": 3, "hours": 1})}
    day = date(2026, 12, 24)
    retrieval.attach_documents("ed", records, {"EDXX": remote}, day, day, live=True)
    assert records["EDXX"]["source_document"] == {
        "url": "https://www.autorouter.aero/webdav/Germany/EDXX%20-%20A%20%26%20B%20%231/Airport/AD%202%20EDXX.pdf",
        "pages": {"fuel": 3, "hours": 1},
    }


def test_austrian_links_use_only_published_matching_icaos(monkeypatch):
    import requests

    response = requests.Response()
    response.status_code = 200
    response._content = b'''
        <a href="PART_3/AD_2/SRY/AD_2_LOXX/LO_AD_2_LOXX_en.pdf">LOXX</a>
        <a href="PART_3/AD_2/PRI/AD_2_LOYY/LO_AD_2_LOXX_en.pdf">wrong</a>'''
    monkeypatch.setattr(requests, "get", lambda *a, **kw: response)
    records = {i: valid_record(icao=i) for i in ("LOXX", "LOYY")}
    paths = {i: f"Austria/{i} - Test/Airport/AD 2 {i}.pdf" for i in records}
    day = date(2026, 12, 24)
    retrieval.attach_documents("lo", records, paths, day, day, live=True)
    assert records["LOXX"]["source_document"]["url"] == (
        "https://eaip.austrocontrol.at/lo/261224/PART_3/AD_2/SRY/AD_2_LOXX/LO_AD_2_LOXX_en.pdf")
    assert records["LOYY"]["source_document"]["url"] == retrieval.chart_url(paths["LOYY"])


def test_sia_edition_is_cycle_start_not_run_date():
    record = valid_record(source_pages={"fuel": 8}, source_updated="2026-10-01")
    retrieval.attach_documents("lf", {"LFAV": record}, {}, date(2026, 11, 26),
                               date(2026, 12, 23), live=True)
    doc = record["source_document"]
    assert "/eAIP_26_NOV_2026/" in doc["url"] and doc["url"].endswith("/AD-2.LFAV.pdf")
    assert doc["updated"] == "2026-10-01" and doc["pages"] == {"fuel": 8}


def test_no_pdf_is_recorded_not_fatal(tmp_path):
    client = _france_fixture()
    # Aerodrome folder with an empty VFR listing.
    client._listings["France"].append("LFZZ - No Charts/")
    client._listings["France/LFZZ - No Charts/VFR"] = []
    results = retrieve_france(str(tmp_path), client=client, sleep=lambda s: None)
    by_icao = {r.icao: r for r in results}
    assert by_icao["LFZZ"].outcome == "no-pdf"
    assert not (tmp_path / "LFZZ.pdf").exists()


def test_retry_then_success(tmp_path):
    client = _france_fixture()
    target = "France/LFAV - Valenciennes Denain/VFR/AD 2 LFAV VAC.pdf"
    client._fail_first[target] = 2  # fail twice, succeed on 3rd
    results = retrieve_france(
        str(tmp_path), client=client, retries=3, backoff=0.0, sleep=lambda s: None
    )
    by_icao = {r.icao: r for r in results}
    assert by_icao["LFAV"].outcome == "downloaded"
    assert client.download_calls.count(target) == 3


def test_retry_exhausted_records_error(tmp_path):
    client = _france_fixture()
    target = "France/LFOH - Le Havre/VFR/AD 2 LFOH VAC.pdf"
    client._fail_first[target] = 99  # always fail
    results = retrieve_france(
        str(tmp_path), client=client, retries=3, backoff=0.0, sleep=lambda s: None
    )
    by_icao = {r.icao: r for r in results}
    assert by_icao["LFOH"].outcome.startswith("error:")
    assert not (tmp_path / "LFOH.pdf").exists()  # partial cleaned up


def test_missing_credentials_errors_without_client(tmp_path, monkeypatch):
    monkeypatch.delenv("AUTOROUTER_USER", raising=False)
    monkeypatch.delenv("AUTOROUTER_PASS", raising=False)
    with pytest.raises(MissingCredentialsError):
        retrieve_france(str(tmp_path), client=None)


def test_keyboard_interrupt_propagates_and_does_not_hang(tmp_path):
    # A Ctrl-C during a download must abort the whole fetch promptly, not get
    # swallowed into an "error:" result nor block on the submitted queue.
    class _InterruptingClient(MockWebDav):
        def download_to_bytes(self, remote_path: str) -> bytes:
            raise KeyboardInterrupt

    fx = _france_fixture()
    client = _InterruptingClient(fx._listings, fx._files)
    with pytest.raises(KeyboardInterrupt):
        retrieve_france(str(tmp_path), client=client, sleep=lambda s: None)
