"""Shared chart retrieval from the autorouter WebDAV.

This is the shared source of chart documents (ADR-0004); country parsers
never fetch. Retrieval lays out one PDF per
aerodrome as `<dest_dir>/<ICAO>.pdf`, which is exactly what a parser's
`chart_paths()` expects.

Credentials come only from env vars AUTOROUTER_USER / AUTOROUTER_PASS (portable;
GitHub secrets in CI, shell/.env locally). Fetching is polite: bounded
concurrency, retry with exponential backoff, a descriptive User-Agent, and a
fresh fetch each run (no cross-run cache). Secrets are never logged.

The WebDAV client is injected (a small protocol) so the download/discovery logic
is unit-testable without a network or real credentials.
"""

from __future__ import annotations

import os
import re
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Callable, Protocol
from urllib.parse import quote

from avgasmap.interface import CountryParser, FuelRecord
from avgasmap.logconfig import get_logger

log = get_logger(__name__)

WEBDAV_ROOT = "https://www.autorouter.aero/webdav"
USER_AGENT = "AVGAS-Map/0.1 (+https://github.com/; aerodrome AVGAS map pipeline)"

DEFAULT_WORKERS = 6
DEFAULT_RETRIES = 3
DEFAULT_BACKOFF = 1.5  # seconds, exponential base


def chart_url(remote_path: str, root: str = WEBDAV_ROOT) -> str:
    """Encode the exact listing path, never the local filename or a signed URL."""
    segments = remote_path.split("/")
    if len(segments) != 4 or any(s in ("", ".", "..") for s in segments):
        raise ValueError("Unexpected chart path")
    return root.rstrip("/") + "/" + "/".join(quote(s, safe="") for s in segments)


def _austrian_documents(edition: str) -> dict[str, str]:
    """Only use PDF links actually advertised in the dated Austro Control index."""
    import requests

    base = f"https://eaip.austrocontrol.at/lo/{edition}/"
    try:
        response = requests.get(base + "ad_2.htm", timeout=15, headers={"User-Agent": USER_AGENT})
        response.raise_for_status()
    except requests.RequestException as exc:
        log.warning("Austrian index unavailable (%s); retaining Autorouter document links", exc)
        return {}
    links = re.findall(
        r'''href=["'](PART_3/AD_2/(?:PRI|SRY)/AD_2_(LO[A-Z]{2})/LO_AD_2_\2_en\.pdf)["']''',
        response.text, re.I,
    )
    if not links:
        log.warning("No Austrian AD 2 index links found; retaining Autorouter document links")
    return {icao: base + path for path, icao in links}


def attach_documents(code: str, records: dict[str, FuelRecord], remote_paths: dict[str, str],
                     cycle_start: date, cutoff: date, *, live: bool) -> None:
    """Prefer a publisher's edition, otherwise use the precise path we read."""
    public = {}
    if code == "lo" and live and any(r["avgas_grades"] for r in records.values()):
        public = _austrian_documents(cutoff.strftime("%y%m%d"))
    elif code == "lf":
        month = "JAN FEB MAR APR MAY JUN JUL AUG SEP OCT NOV DEC".split()[cycle_start.month - 1]
        edition = f"{cycle_start.day:02}_{month}_{cycle_start.year}"
        base = f"https://www.sia.aviation-civile.gouv.fr/media/dvd/eAIP_{edition}/Atlas-VAC/PDF_AIPparSSection/VAC/AD"
        public = {icao: f"{base}/AD-2.{icao}.pdf" for icao in records}
    for icao, record in records.items():
        if not record["avgas_grades"]:
            continue
        url = public.get(icao)
        if not url and icao in remote_paths:
            url = chart_url(remote_paths[icao])
        if not url:
            continue
        record["source_document"] = {"url": url, "pages": record.get("source_pages", {})}
        if "source_updated" in record:
            record["source_document"]["updated"] = record["source_updated"]


class ChartListing(Protocol):
    def list(self, remote_path: str) -> list[str]: ...


class WebDavClient(ChartListing, Protocol):
    def download_to_bytes(self, remote_path: str) -> bytes: ...


@dataclass
class CopiedCharts:
    """Read a copied autorouter tree in place without credentials or a mount."""

    root: Path

    def list(self, remote_path: str) -> list[str]:
        return [p.name + ("/" if p.is_dir() else "") for p in (self.root / remote_path).iterdir()
                if not p.is_symlink()]

    def select(self, parser: CountryParser) -> tuple[dict[str, str], list[str]]:
        paths = {}
        missing = []
        for icao, folder in list_aerodromes(self, parser).items():
            chart = find_chart(self, parser, icao, folder)
            if chart:
                paths[icao] = str(self.root / chart)
            else:
                missing.append(icao)
        return paths, missing


class MissingCredentialsError(RuntimeError):
    pass


def _require_credentials() -> tuple[str, str]:
    user = os.environ.get("AUTOROUTER_USER")
    pw = os.environ.get("AUTOROUTER_PASS")
    if not user or not pw:
        raise MissingCredentialsError(
            "AUTOROUTER_USER / AUTOROUTER_PASS must be set (env or .env). "
            "No fetch performed."
        )
    return user, pw


class Webdav3Client:
    """Adapter around webdavclient3 implementing WebDavClient.

    Constructed lazily (only when a real fetch runs) so tests and offline/dry
    runs never import or require the dependency or credentials.
    """

    def __init__(self, user: str, password: str, root: str = WEBDAV_ROOT, timeout: int = 60):
        from webdav3.client import Client  # imported lazily

        self._root = root.rstrip("/")
        self._auth = (user, password)
        self._timeout = timeout
        self._client = Client(
            {
                "webdav_hostname": root,
                "webdav_login": user,
                "webdav_password": password,
                "webdav_timeout": timeout,
            }
        )

    def list(self, remote_path: str) -> list[str]:
        from webdav3.exceptions import RemoteResourceNotFound

        try:
            return self._client.list(remote_path)
        except RemoteResourceNotFound as exc:
            raise FileNotFoundError(remote_path) from exc

    def download_to_bytes(self, remote_path: str) -> bytes:
        # NOTE: we do NOT use webdavclient3's download_from here. In 3.14.6 it
        # unconditionally reads response.headers['content-length'] for a progress
        # callback, which KeyErrors against the autorouter server (it responds
        # without that header, likely chunked). A plain authenticated GET is
        # simpler and robust. URL-encode each path segment, preserving slashes.
        import requests

        url = chart_url(remote_path, self._root)
        resp = requests.get(
            url, auth=self._auth, timeout=self._timeout,
            headers={"User-Agent": USER_AGENT},
        )
        resp.raise_for_status()
        return resp.content


@dataclass
class RetrievalResult:
    icao: str
    outcome: str  # "downloaded" | "no-pdf" | "error: ..."
    local_path: str | None = None
    remote_path: str | None = None


def list_aerodromes(client: ChartListing, parser: CountryParser) -> dict[str, str]:
    folders = {}
    for entry in sorted(client.list(parser.source.directory)):
        match = re.match(r"^([A-Z]{4})\b", entry)
        if not entry.endswith("/") or not match or not re.fullmatch(parser.icao_pattern, match[1]):
            continue
        icao = match[1]
        if icao in folders:
            raise ValueError(f"Ambiguous WebDAV directories for {icao}")
        folders[icao] = entry.rstrip("/")
    return folders


def find_chart(client: ChartListing, parser: CountryParser, icao: str, folder: str) -> str | None:
    source = parser.source
    directory = f"{source.directory}/{folder}/{source.subdirectory}"
    try:
        files = client.list(directory)
    except FileNotFoundError:
        return None
    pattern = re.compile(source.filename.format(icao=icao), re.IGNORECASE)
    matches = [name for name in files if pattern.fullmatch(name)]
    if len(matches) > 1:
        raise ValueError(f"Ambiguous chart selection for {icao}")
    return f"{directory}/{matches[0]}" if matches else None


def _download_with_retry(
    client: WebDavClient,
    remote_path: str,
    dest_path: str,
    retries: int,
    backoff: float,
    sleep: Callable[[float], None],
) -> None:
    last_exc: Exception | None = None
    for attempt in range(retries):
        try:
            data = client.download_to_bytes(remote_path)
            with open(dest_path, "wb") as fh:
                fh.write(data)
            return
        except Exception as exc:  # noqa: BLE001 — retry any transport error
            last_exc = exc
            if attempt < retries - 1:
                sleep(backoff ** attempt)
    # Clean up any partial file.
    if os.path.exists(dest_path):
        os.remove(dest_path)
    raise last_exc  # type: ignore[misc]


def retrieve(
    parser: CountryParser,
    dest_dir: str,
    client: WebDavClient | None = None,
    *,
    workers: int = DEFAULT_WORKERS,
    retries: int = DEFAULT_RETRIES,
    backoff: float = DEFAULT_BACKOFF,
    sleep: Callable[[float], None] = time.sleep,
) -> list[RetrievalResult]:
    """Fetch the provider's selected PDFs into dest_dir as <ICAO>.pdf.

    If `client` is None, a real Webdav3Client is built from env-var credentials.
    Bounded concurrency + retry/backoff keep it polite. Returns per-aerodrome
    outcomes (including no-pdf / error) for the processing report.
    """
    os.makedirs(dest_dir, exist_ok=True)

    if client is None:
        user, pw = _require_credentials()
        log.info("Connecting to autorouter WebDAV")
        client = Webdav3Client(user, pw)

    log.info("Listing aerodromes under %s/%s ...", WEBDAV_ROOT, parser.source.directory)
    folders = list_aerodromes(client, parser)
    total = len(folders)
    log.info("Found %d %s aerodrome folders; fetching PDFs with %d workers",
             total, parser.code, workers)

    def work(icao: str) -> RetrievalResult:
        dest = os.path.join(dest_dir, f"{icao}.pdf")
        try:
            remote = find_chart(client, parser, icao, folders[icao])
            if not remote:
                return RetrievalResult(icao, "no-pdf")
            _download_with_retry(client, remote, dest, retries, backoff, sleep)
            return RetrievalResult(icao, "downloaded", dest, remote)
        except Exception as exc:  # noqa: BLE001
            return RetrievalResult(icao, f"error: {exc}")

    results: list[RetrievalResult] = []
    done = ok = failed = missing = 0
    # Log progress every ~5% (at least every 10) so a long fetch shows movement.
    step = max(10, total // 20) if total else 1
    # Keep our own pool handle so a Ctrl-C can shut it down WITHOUT waiting for
    # the whole submitted queue to drain. A plain `with ThreadPoolExecutor(...)`
    # block calls shutdown(wait=True) on exit, which blocks until every one of
    # the ~400 already-submitted downloads finishes — making Ctrl-C feel dead.
    pool = ThreadPoolExecutor(max_workers=max(1, workers))
    try:
        futures = {pool.submit(work, f): f for f in folders}
        for fut in as_completed(futures):
            res = fut.result()
            results.append(res)
            done += 1
            if res.outcome == "downloaded":
                ok += 1
            elif res.outcome == "no-pdf":
                missing += 1
            else:
                failed += 1
                log.warning("  %s: %s", res.icao, res.outcome)
            # Progress line reports success/failure so health is visible, not
            # inferred from the warnings above (done counts every outcome).
            if done % step == 0 or done == total:
                log.info("  processed %d/%d — %d ok, %d failed, %d no-pdf",
                         done, total, ok, failed, missing)
    except KeyboardInterrupt:
        # Drop all pending downloads immediately and don't wait; only the few
        # in-flight requests (each bounded by the client timeout) linger.
        log.warning("Interrupted — cancelling %d pending downloads ...",
                    total - done)
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    finally:
        # Normal completion still needs an explicit shutdown (no `with` block).
        pool.shutdown(wait=False)

    log.info("Retrieval done: %d downloaded, %d no-pdf, %d errors",
             ok, missing, failed)

    results.sort(key=lambda r: r.icao)
    return results
