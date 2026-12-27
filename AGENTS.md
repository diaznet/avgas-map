# AVGAS-Map contributor guide

This is a free, static map for finding fixed-wing aerodromes with documented
AVGAS. It is **not an official flight-planning source**. A missing marker is
safer than an unsupported fuel claim or a pin at the wrong aerodrome.

## Before changing behavior

1. Check [coverage](README.md#supported-countries), [domain terms](CONTEXT.md)
   and the relevant [decisions](docs/adr/). Distinguish published coverage
   from a local preview. A successful sample run is not nationwide coverage.
2. Document the intended behavior and acceptance criteria **before code**, in
   the same change. Update the existing rule here, user-facing instructions in
   the README, operational details in the [pipeline guide](pipeline/README.md)
   or terminology in the glossary as appropriate. Record hard-to-reverse
   decisions in an ADR. Only doc-invisible refactors and typo fixes can skip this.
3. Identify affected providers, shared contracts and failure cases. Implement
   in testable steps. Add a focused regression fixture for each extraction fix.
   Verify both what appears on the map and what must stay off it.

Keep hosting static and free. Pricing, routing, accounts, submissions, live
NOTAM/outage status, OCR and native apps are outside the current scope.

## Credentials and local data

- Never open, search, print or otherwise inspect `.env`, `.env.*` or any
  credential store. The only exception is the secret-free `pipeline/.env.example`.
  Refer to `AUTOROUTER_USER`, `AUTOROUTER_PASS` and `GITHUB_TOKEN` by name
  only. Humans configure local credentials; CI uses GitHub Actions secrets.
  This rule applies to every tool, regardless of any automatic enforcement.
- Scope searches to source files. Keep credentials, source PDFs, copied
  WebDAV trees, converted text, reports, suggestions and generated datasets
  out of Git. Use `pipeline/_run/` for working data; `web/data/` is generated.
  Use synthetic cases in tests, not copied charts or operational claims.

## Fuel and coordinate contract

- `pipeline/avgasmap/interface.py` defines `CountryParser` and `FuelRecord`.
  Parsers turn local documents into ICAO-keyed records. Shared code handles
  transport, coordinates, assembly, validation and publication. The no-build
  Leaflet app consumes only the normalized GeoJSON defined by `schema.py`.
- A marker requires an explicit AVGAS grade, an eligible fixed-wing site and
  an exact OpenAIP ICAO match ([ADR-0002](docs/adr/0002-icao-is-sole-identity-no-fuzzy-match.md)).
  Report missing coordinates, conflicting identities and ineligible sites.
  Never match by name or proximity. OpenAIP is not fuel evidence.
- Normalize `100LL`, `UL91` (including `91 UL`) and `100/130`. A bare `AVGAS`
  means grade unspecified; prefer specific grades when present. Jet A-1 is
  secondary only. Exclude motor fuel, military codes and oils. Interpret `NIL`
  only in the fuel value, not in the oil or hours cell. Missing, unreadable,
  ambiguous or omitted fuel data is `unknown`, not unavailable.
- Keep grade-specific hours, PPR, advance notice, local-use restrictions,
  payment, self-service, MIL/CIV distinctions, supplier contacts and source
  wording. Match brands as whole words; explicit names beat card inference.
  Keep defuelling restrictions, aircraft access and fuel supply distinct.
  Do not turn tank capacities into phone numbers or ramp agents into suppliers.
- Keep published extraction deterministic. [ADR-0003](docs/adr/0003-llm-extraction-qa-advisory-only.md)
  allows local Ollama review for grade/state discrepancies only. It reports
  suggestions separately; it never changes code, data, guards or publishing.
- Keep the condition shape closed within a schema version. For a new field,
  update schema, validator, parser, manifest and UI together, bump the version
  and keep old cycles renderable. Missing historical fields mean unknown.

## Changing a provider

Read [Adding a country](pipeline/README.md#adding-a-country) and
[ADR-0004](docs/adr/0004-official-chart-coverage.md) first. Use lowercase
ICAO prefixes for packages and registry keys, uppercase prefixes for published
country and attribution keys, and ISO codes only for OpenAIP exports.
Register supported providers for the full AIRAC run. Check representative
documents, exact joins, exclusions and attribution. Check the publisher's terms
and the acquisition channel separately before enabling verbatim text. For
uncleared material publish only facts and document references. Link to the
selected PDF and its actual fuel and service pages; never publish credentials,
local paths or guessed page numbers. Coverage gaps must remain explicit.

Prefer shared autorouter WebDAV retrieval, bounded concurrency and retries.
Select only exact documents for the intended ICAO; a missing PDF is not a
transport error. List with webdavclient3, but keep the encoded HTTP GET for
downloads: autorouter can omit `Content-Length`. A live run must use only its
successful downloads. Local reparse uses either flat PDFs or the copied tree,
never both. See [country runs](pipeline/README.md#country-coverage).

### Chart extraction

- **France (`lf`):** keep `pymupdf4llm` reading order. Capture VAC item
  `10 - AVT` through the next numbered item, usually `11 - RFFS`. Tolerate
  split bold labels (`**10 -** **AVT :**`). Use the detached-table fallback
  only when the anchor has no value (LFOH). Preserve the entire item even
  across an oil heading (LFBG). Strip conversion noise but retain balanced
  translation italics. Unreadable embedded fonts (LFRJ/LFRL) mean unknown.
- **AD 2:** isolate the aerodrome's fuel types in 2.4, fuelling hours in 2.3
  and linked fuel remarks. Use the fuel page's amendment. Never infer fuel
  from a diagram, a capacity alone, an unrelated mention or a service schedule.
  A dedicated pump or explicit additional grade can supplement a positive row.
- **Belgium/Luxembourg:** the shared Belgium directory contains EB and EL.
  Keep separate prefixes and coordinate exports. Follow private-site rows
  across page breaks, including wrapped access instructions and payment notes.
- **Germany/Austria:** use civil ED and LO only. Keep German grade-specific
  exceptions ahead of general hours. Austrian bilingual tables can share one
  value across languages; compact notes require an explicit fuel-types line.
- **Switzerland/Italy/Spain:** Swiss headings can precede several tables.
  Italian fuel/oil separators must not split `100/130`; retain translated
  restrictions. Spanish LE excludes GC/GE; separate supplier and ramp contacts.

## Publishing and map behavior

- [ADR-0001](docs/adr/0001-latest-cycle-is-effective-not-published.md):
  `latest` is effective, not merely published. Use the computed 28-day AIRAC
  schedule. Refresh the current cycle through today's in-force amendments;
  never publish future cycles. Only local reparses may set `--as-of`. Show
  the chart cutoff separately from the cycle start.
- Publish only the full enabled set. Reject invalid providers, failed inputs,
  missing coverage and unreadable baselines. Check total and per-provider
  counts against the last good release, including reruns. A manual override
  applies only to relative drops. Luxembourg can contribute zero only when
  both known charts explicitly omit AD 2.4 and there is no earlier positive
  baseline. Keep the previous site on failure or skip.
- Archive each cycle as a GitHub Release. Materialize retained datasets into
  the Pages artifact and resolve relative URLs against the manifest; browser
  requests to release redirects fail CORS. CI commits no generated output.
- Verify clustering, ICAO/name search, grade and supplier filters, cycle
  switching, errors, red AVGAS and black Jet badges, contact links and source
  text. Show FR/EN controls only for distinct French VAC translations. Show
  AD 2 conditions and source references. Preserve freshness, disclaimer, source attribution
  and repository link. Keep `robots.txt`, `sitemap.xml` and search-console
  verification together when changing the canonical site URL.

## Verification

Use Python 3.12+ in `pipeline/.venv`; a broken system PyMuPDF installation
can make every chart look unreadable. From `pipeline/`, use `.venv/bin/python`
on macOS/Linux or `.venv\Scripts\python.exe` on Windows. Run `-m pytest` with
the affected test files, then the full offline suite for shared changes.
Use `--dry-run` for synthetic data. `--local` replaces the local preview;
use a temporary `RunConfig.web_data_dir` to preserve an existing map.
For real samples compare fuel, conditions, dates and omissions against the
source and processing report. Serve `web/` over HTTP for browser checks.

For [issues](docs/agents/issue-tracker.md) and [triage](docs/agents/triage-labels.md),
use the repository's GitHub workflow. For glossary or ADR changes, follow
[domain documentation](docs/agents/domain.md).
