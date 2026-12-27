# AVGAS-Map pipeline

The Python data pipeline: retrieve aerodrome charts, parse fuel info per country,
join coordinates from OpenAIP, validate/assemble a normalized GeoJSON dataset,
and publish it per AIRAC cycle.

For the quickstart (install, generate locally, preview the map) see the
[top-level README](../README.md#run-locally). This file covers the internals.

## Module map

```
avgasmap/
  schema.py          normalized dataset schema + validator (the contract)
  interface.py       CountryParser protocol + FuelRecord type
  retrieval.py       shared autorouter WebDAV fetch (bounded, retrying, polite)
  coordinates.py     OpenAIP fetch + ICAO coordinate join
  assemble.py        parsers -> AVGAS-only features -> validated dataset
  airac.py           AIRAC cycle date arithmetic + today-gate
  airac_cli.py       tiny CLI used by the CI gate (--today)
  validate.py        never-worse guard (floor + relative-drop)
  publish.py         GitHub Release asset + manifest generation
  report.py          processing report (job summary + artifact)
  pipeline.py        orchestration (compose all stages)
  providers/
    lf/              the France parser (VAC 10-AVT), keyed by ICAO prefix "lf"
    ad2.py           shared AD 2 extraction and English table layout
    eb/ ed/ el/ le/ li/ lo/ ls/  national AD 2 layout rules
    fuel.py          grade and Jet A-1 recognition
    conditions.py    condition flags from isolated fuel text
run_pipeline.py      CLI entry point
```

The **normalized dataset is the contract** (`schema.py`): every parser's output
and the published GeoJSON conform to it. Country-specific quirks stay inside the
provider; retrieval, the OpenAIP join, assembly, guard, and publish are shared.

## Credentials

The pipeline reads credentials **only** from environment variables
`AUTOROUTER_USER` / `AUTOROUTER_PASS` — it is OS-agnostic and knows nothing about
where they come from.

- **CI:** GitHub Actions secrets, injected as env vars for the run.
- **Local:** export them in your shell, or copy `.env.example` to a `.env` at the
  **repository root** and fill them in. `run_pipeline.py` loads that `.env` if
  `python-dotenv` is installed and the file exists. The `.env` is gitignored and
  must never be committed; it is never used in CI.
- **Agents must never read `.env` or other secrets.** Follow the
  [credential rules](../AGENTS.md#credentials-and-local-data). Only the
  secret-free `.env.example` template is available to agents.
- Only live WebDAV retrieval needs credentials. Reparse uses local charts and
  still fetches OpenAIP. Dry runs require neither network nor credentials.
- On macOS the live CLI uses `truststore` for system certificate verification.
  Refresh the project virtual environment from `requirements.txt` before use.

## Country coverage

The default build runs France and all seven AD 2 providers. GitHub Actions
retrieves their charts afresh. The public AD 2 features contain normalized
conditions, issuer and amendment; verbatim AD 2 text stays local. A rerun
of the in-force cycle admits amendments through the run date, recorded as
`chart_cutoff` when later than cycle start. A future cycle cannot publish.

Schema v3 records direct PDF references and one-based page positions for
identified fuel and service rows. The map displays these independently of
whether publication of the source wording is permitted. A flat PDF without
its original path cannot establish an Autorouter link. SIA and Austro Control
edition links are distinct from the rolling, login-required WebDAV mirror.
Older releases keep their original schema and section references.

Use **lowercase ICAO prefixes**, not ISO codes. From `pipeline/` with the
project virtual environment active, preview all providers with **synthetic**
charts and coordinates (not for navigation):

```bash
python run_pipeline.py --local --dry-run --cycle 2612 --country lf \
  --country eb --country el --country ls --country li --country le \
  --country ed --country lo
```

For copied autorouter charts, preserve the original folders, e.g.
`_run/webdav/Italy/LIPU - Padova/Airport/AD 2 LIPU.pdf`. Use the cycle
corresponding to the copy and a clean workspace per edition. From `pipeline/`:

```bash
python run_pipeline.py --local --cycle 2612 --as-of 2026-12-23 --workspace _run --reparse-only \
  --country eb --country ls --country li --country le --country ed --country lo
```

Select only the countries present. Reparse never connects to autorouter but
does fetch OpenAIP coordinates. If `_run/pdf/<prefix>/` exists it takes
precedence for that provider, even when empty: use `<ICAO>.pdf` there. The
copied tree is only used in **local reparse** mode and is never modified.
Omit both `--reparse-only` and `--as-of` for authenticated WebDAV retrieval. Inspect
`_run/report.md` for skipped sites before interpreting results.
Local output replaces the local `web/data/index.json`, not the published map.

For civil Germany (`ed`, coordinates from `de`) and Austria (`lo`, coordinates
from `at`), use `Germany/` and `Austria/` under `_run/webdav/` with the same
`<ICAO> - <name>/Airport/AD 2 <ICAO>.pdf` layout.
An unexplained empty provider fails the guard. German `ET` and the separate
`Germany Military/` directory are not selected.

The following observations are from 261 copied AD 2 texts for cycle 2612,
not a live count. Six AD 2 providers had confirmed AVGAS. The two Luxembourg
documents omitted the fuel section; no fuel claim is made for either.

| Provider | Evidence and limits |
|---|---|
| Belgium `eb` | 42 copied AD 2 texts: 6 with AVGAS (EBNM, EBSG, EBSH, EBSP, EBST, EBZR), 19 with AD 2.4 intentionally omitted, 12 blank fuel cells, 5 military-only fuel lists. Access restrictions are distinct from fuel details. EBNM lists UL91 at a pump; EBST lists it in the types row. EBKT diagrams are not fuel evidence. |
| Germany `ed` | 42 of 47 copied DFS texts with AVGAS; 5 Jet-only. EDDG and EDVE also list UL91. At EDDN the general H24 entry is qualified by narrower AVGAS hours in AD 2.4. EDTL transfer incomplete. |
| Austria `lo` | 4 of 38 copied texts with AVGAS: LOGF, LOGO, LOGP and LOLS. No confirmed fuel entry in the other 34. LOGF and LOLS use a 27 Nov 2026 amendment, after the cycle start. LOAB transfer incomplete. |
| Luxembourg `el` | EL folders are under `Belgium/`; coordinates still use `lu`. ELNT and ELUS explicitly omit AD 2.4. At ELLX (2613), headings for later sections precede the fuel table in PDF reading order. Bound row 2 by its unnumbered oil label, not AD 2.5. Read row 8 separately for hours and use the fuel page's amendment, even when its date comes first. |
| Switzerland `ls` | 5 of 6 with AVGAS. Fuel/oil tables may omit the oil line; a defuelling restriction is not a fuel denial. LSZC was Jet-only. LSZG parking diagrams alone are not sufficient evidence. |
| Italy `li` | 39 of 78 with AVGAS. Read ENAV bilingual fuel rows, translated hours and service notes. LIBD also lists UL91 in a remark. Generic AVGAS does not imply 100LL. Check club access and prior notice in the source text. |
| Spain `le` | 34 of 48 with AVGAS, including Santander (LEXJ). Keep supplier contacts separate from ramp agents. Excludes GC/GE and ambiguous shared-ICAO documents. |
| Andorra, Monaco | Only civil heliports (OpenAIP type 7) found in both exports. No provider. |

These are sample observations, **not current fuel advice**. The parser requires
a matching ICAO heading and identifiable fuel value in AD 2.4. It reads
refuelling hours from AD 2.3, linked remarks, and the source amendment where
available. Scanned, translated-only or unsupported tables need further work;
missing information is not evidence of unavailable fuel. Never infer fuel from
OpenAIP. Direct national retrieval in the pipeline is disabled: no confirmed mirror gap and
reuse clearance yet (see [ADR-0004](../docs/adr/0004-official-chart-coverage.md)
and [ENAIRE's notice](https://www.enaire.es/aviso_legal), section 6).

## CLI

```
python run_pipeline.py [--country CC ...] [--cycle YYNN] [--local] [--dry-run]
                       [--reparse-only] [--as-of YYYY-MM-DD]
                       [--override-guard] [--workspace DIR]
```

- `--dry-run` — build from bundled fixtures; no network, no publish.
- `--local` — write `web/data/dataset-<cycle>.geojson` + `index.json` instead of
  publishing a Release (for local preview).
- `--cycle YYNN` — force a cycle, bypassing the today-is-AIRAC gate.
- `--as-of YYYY-MM-DD` — only with `--local --reparse-only --cycle`. Include
  amendments through this date, which must fall within the selected cycle and
  cannot be in the future. The local manifest, map and report identify the cutoff.
  Cached reparses default to the cycle start. Fresh current-cycle runs use today.
- `--override-guard` — bypass only the relative-drop checks, never the
  production floor, provider failures or missing providers.
- `--workspace DIR` — where intermediate files and `report.md` are written
  (default: a temp dir; CI points this somewhere the artifact upload can find).

Exit code is non-zero on failure, so CI aborts the deploy
and the previously deployed site stays live.

## AIRAC dates

Computed, not stored (`airac.py`). Cycles are a fixed 28-day period anchored to
cycle `2001` = 2020-01-02; `effective_date(cycle)` and `cycle_for_date(date)` are
pure arithmetic. The cycle id is `YYNN` (year's last two digits + 1-based ordinal
within the year). No calendar file to maintain. Verified in tests against known
dates (e.g. 2505 = 2025-05-15).

## The never-worse guard

Before publishing, `validate.check()` compares the new feature count against the
most recent successfully published count:

- **Absolute floor** (`DEFAULT_FLOOR = 200`) — always enforced; catches total
  breakage (e.g. a failed fetch producing near-zero features).
- **Relative drop** (`DEFAULT_MAX_DROP = 0.20`) — aborts on a >20% drop vs. the
  previous publish; catches partial breakage. Bypass with `--override-guard`
  for a legitimately large change (the floor still applies).

The baseline comes from the latest release asset, counted by ICAO prefix even
for older schemas. Relative checks apply both globally and by provider.
An unreadable baseline, retrieval errors, a rejected provider, a missing
previously published provider or unexplained zero joined features blocks
publication. Luxembourg may have zero only if ELNT and ELUS were read, every
EL record explicitly omits AD 2.4 and no EL marker was previously published.
Only the complete enabled set can publish. Explicit
country previews and offline fixtures use a one-feature minimum instead of 200.

## OpenAIP endpoint

Configured in `coordinates.py`:

```
OPENAIP_EXPORT_BASE   = "https://storage.openaip.net/openaip-system-exports/"
OPENAIP_KEY_TEMPLATE  = "{country}_apt.geojson"   # e.g. fr_apt.geojson
```

These are the single place to update if OpenAIP relocates its export again
(it has before). The join is by exact ICAO code — no fuzzy matching (see
[ADR-0002](../docs/adr/0002-icao-is-sole-identity-no-fuzzy-match.md)).

## Tests

```bash
# from pipeline/, with the venv active
python -m pytest
```

The offline suite uses synthetic VAC and AD 2 examples. It covers the
[chart extraction rules](../AGENTS.md#chart-extraction), coordinate joins,
preview scope and publishing guards. Compare parser changes with authorized
local PDFs as well: synthetic text cannot establish actual PDF reading order.

## Adding a country

Providers are named by their **lowercased ICAO prefix** (see
[CONTEXT.md](../CONTEXT.md) "Country parser"), e.g. `lf` for France — not the
ISO country code.

Add a `providers/<icao_prefix>/` package implementing the `CountryParser`
protocol:

- `code` — the lowercased ICAO prefix (the package name), e.g. `"le"`.
- `icao_pattern` — regex an ICAO must match, e.g. `r"^LE[A-Z]{2}$"`.
- `openaip_iso` — ISO country code(s) for the OpenAIP fetch, e.g. `["es"]`
  (this is the only place the ISO code is used).
- `source` — WebDAV directory, subdirectory, exact chart pattern and publisher.
- `chart_paths(country_dir)`, `parse(icao, chart_path, md_dump_dir)` and
  `parse_text(icao, text) → FuelRecord`.

Add offline cases in `tests/fixtures/` and check real charts, joined records,
exclusions and source permissions. Register it in `providers/__init__.py`.
Dataset `country` and
attribution keys use the uppercase ICAO prefix.
