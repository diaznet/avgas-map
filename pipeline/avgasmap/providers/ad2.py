"""Conservative parser for English, numbered AD 2 tables in text PDFs."""

from __future__ import annotations

import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from avgasmap.interface import ChartSource, FuelRecord
from avgasmap.logconfig import get_logger
from avgasmap.providers.conditions import detect_conditions
from avgasmap.providers.fuel import avgas_grades, has_jet_a1

log = get_logger(__name__)


@dataclass
class FuelFields:
    types: str = ""
    source: str = ""
    amdt: str | None = None
    effective_from: str | None = None
    additional_grades: str = ""


def single(pattern: str, text: str) -> str:
    """Accept exactly one bounded value, never guess between duplicate rows."""
    matches = re.findall(pattern, text, re.I | re.M | re.S)
    return matches[0].strip() if len(matches) == 1 else ""


def chart_date(value: str) -> str:
    normalized = value.replace("-", " ")
    fmt = "%d %b %Y" if len(normalized.split()[-1]) == 4 else "%d %b %y"
    return datetime.strptime(normalized, fmt).date().isoformat()


def source_pages(pages: list[str], source: str) -> dict[str, int]:
    """Locate row labels, not section headings or repeated grade mentions."""
    labels = {
        "fuel": r"^[ \t]*(?:2[ \t]+)?(?:Fuel(?:/oil)? types?|Tipi di carburante/Olio)[ \t]*(?::|$)",
        "hours": r"^\s*\d{1,2}\s+(?:Rifornimento|Fuelling|Betankung)[ \t]*$",
        "facilities": r"^[ \t]*Fuelling facilities and capacity[ \t]*$",
    }
    if "AD 2.20:" in source:
        labels["restrictions"] = r"^Self-service tank[ \t]*$"
    elif "Aerodrome access:" in source:
        labels["restrictions"] = r"^(?:Non-home based pilots:|Aerodrome strictly PPR|Jet aircraft operations not allowed)"
    positions = {}
    for key, pattern in labels.items():
        matches = [n for n, text in enumerate(pages, 1) if re.search(pattern, text, re.I | re.M)]
        if len(matches) == 1:
            positions[key] = matches[0]
    return positions


def _row(section: str, label: str, following: str) -> str:
    # The row number can be on a line of its own and differs between AIPs.
    value = single(
        rf"^\d{{1,2}}\s+{label}[ \t]*:?\s+(.+?)(?=^\d{{1,2}}\s+{following}\b)", section
    )
    if re.search(r"^\d{1,2}\s+(?:Oil|Fuel|Handling|Remarks)\b", value, re.I | re.M):
        return ""
    return value


def _notes(section: str, values: str) -> list[str]:
    remarks = re.search(r"^\d{1,2}\s+Remarks\b(.*)", section, re.I | re.M | re.S)
    if not remarks:
        return []
    refs = set(re.findall(r"\((\d+)\)", values))
    # A supplier block can follow an unrelated ramp directory, or precede it
    # without another footnote number. Keep only the relevant block.
    supplier = (r"(?:(?:CIV: *)?(?:\(\d+\) *)?)"
                r"(?:Fuel(?:ling)?(?: agents?| suppliers?| refuelling agent)?[: ]|"
                r"Requests? (?:of|for) fuel supply|Telephone numbers for fuel supply)")
    notes = re.split(rf"(?=^(?:\(\d+\)|{supplier}))", remarks[1].strip(), flags=re.I | re.M)
    selected = []
    for note in notes:
        ref = re.match(r"\((\d+)\)", note)
        if (ref and ref[1] in refs) or re.match(
            rf"^(?:{supplier}|(?:\(\d+\)\s*)?(?:(?:re)?fuel\w*|AVGAS|100\s*LL|JET A-?1)\b)", note, re.I
        ):
            note = re.split(
                r"^(?:It is (?:mandatory|compulsory) to (?:have|hire|engage)|"
                r"Agreement with handling|Hiring a handling agent|Catering service|MIL: GPU|"
                r"(?:Commercial[^\n]*? )?(?:Ramp agents?|handling agents?)\b)",
                note, maxsplit=1, flags=re.I | re.M,
            )[0].strip()
            if note:
                selected.append(note)
    return selected


def _fuel_fields(icao: str, text: str) -> tuple[str, str]:
    # Require one unambiguous ICAO-specific section. Never scan the entire
    # document for grades: oil, capacity and restrictions also name fuels.
    heading = rf"^{re.escape(icao)}\s+AD\s*2\."
    sections = re.split(heading + r"4\b", text, flags=re.I | re.M)
    if len(sections) != 2:
        return "", ""
    end = re.search(heading + r"5\b", sections[1], re.I | re.M)
    if not end:
        return "", ""
    handling = sections[1][:end.start()]
    types = _row(handling, r"Fuel types?", r"Oil types?")
    if not types:
        return "", ""
    capacity = _row(handling, r"Refuelling(?: capacity)?", r"De-?icing")
    fields = ["Fuel types: " + types]
    if capacity:
        fields.append("Refuelling: " + capacity)
    fields.extend(_notes(handling, types + "\n" + capacity))
    hours = re.search(heading + r"3\b(.*)", sections[0], re.I | re.M | re.S)
    if hours:
        times = _row(hours[1], r"Fuelling", r"Handling")
        if times:
            fields.append("Fuelling: " + times)
            fields.extend(_notes(hours[1], times))
    return types, "\n".join(fields)


class Ad2Parser:
    page_separator = "\n"

    def __init__(self, code: str, iso: str, directory: str, publisher: str):
        self.code = code
        self.icao_pattern = rf"^{code.upper()}[A-Z]{{2}}$"
        self.openaip_iso = [iso]
        self.source = ChartSource(directory, "Airport", r"AD\s*2\s+{icao}\.pdf", publisher)

    def check_dependencies(self) -> None:
        try:
            import pymupdf
        except (ImportError, OSError) as exc:
            raise RuntimeError(f"Cannot import pymupdf with {sys.executable}: {exc}") from exc

    def chart_paths(self, country_dir: str) -> dict[str, str]:
        return {
            path.stem: str(path) for path in sorted(Path(country_dir).glob("*.pdf"))
            if re.fullmatch(self.icao_pattern, path.stem)
        }

    def parse(self, icao: str, chart_path: str, md_dump_dir: str = "") -> FuelRecord:
        import pymupdf

        try:
            with pymupdf.open(chart_path) as doc:
                pages = [page.get_text() for page in doc]
        except (RuntimeError, ValueError, OSError) as exc:
            log.warning("%s: AD 2 conversion failed: %s", icao, exc)
            pages = []
        text = self.page_separator.join(pages)
        if md_dump_dir:
            (Path(md_dump_dir) / f"{icao}.md").write_text(text, encoding="utf-8")
        record = self.parse_text(icao, text)
        if record["avgas_grades"]:
            record["source_pages"] = source_pages(pages, record["source_text"])
        return record

    def extract(self, icao: str, text: str) -> FuelFields:
        before = re.split(rf"^{re.escape(icao)}\s+AD\s*2\.4\b", text, maxsplit=1, flags=re.I | re.M)[0]
        amendments = re.findall(r"\bAMDT[\s_]+(\d{1,3}[/_]\d{2,4})\b", before, re.I)
        dates = re.findall(r"^(?:WEF\s+)?(\d{2}-[A-Z]{3}-\d{2})\b", before, re.I | re.M)
        text = re.sub(r"^AIP\nESPAÑA\nAD 2 *-[^\n]+\n[^\n]+\nAIS-ESPAÑA\n[^\n]+\n", "", text, flags=re.M)
        types, source = _fuel_fields(icao, text)
        return FuelFields(types, source, amendments[-1].replace("_", "/") if amendments else None,
                          chart_date(dates[-1]) if dates else None)

    def parse_text(self, icao: str, text: str) -> FuelRecord:
        text = text.replace("\xa0", " ").replace("_<-_", "")
        try:
            fields = self.extract(icao, text)
        except ValueError as exc:
            log.warning("%s: invalid AD 2 field: %s", icao, exc)
            fields = FuelFields()
        types, source = fields.types, fields.source
        # Unresolved negatives are not evidence of fuel availability.
        restrictions = re.sub(
            r"not available for helicopters having skids\b|information not available\b|"
            r"not available on (?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)\b|"
            r"no fuel needed\b", "", source, flags=re.I,
        )
        if has_jet_a1(types) and not avgas_grades(types):
            restrictions = re.sub(r"\bAVGAS(?:[/ ]100LL)?:?\s+not available\b", "", restrictions, flags=re.I)
        uncertain = re.search(
            r"\b(?:not|no|nil|unavailable|suspended|withdrawn|discontinued|except|without|"
            r"prohibited|formerly|planned|until further notice)\b",
            types, re.I,
        ) or re.search(r"\b(?:unavailable|suspended|withdrawn|not (?:available|AVBL)|no longer|"
                       r"no (?:AVGAS|100\s*LL|JET|fuel))\b", restrictions, re.I)
        grades = [] if uncertain else avgas_grades(types)
        if grades and fields.additional_grades:
            grades = avgas_grades(types + "\n" + fields.additional_grades)
        nil = re.fullmatch(r"(?:NIL|None|No)\.?", types, re.I)
        # Some charts have different phone numbers for Jet and AVGAS.
        conditions = detect_conditions(source, international_phone=True)
        avgas_contact = single(r"^100\s*LL \(AVGAS\)[ \t]*\n(.*?)(?=^\d+\. |\Z)", source)
        if avgas_contact:
            contact = detect_conditions(avgas_contact, international_phone=True)
            for key in ("phone", "email", "website"):
                conditions[key] = contact[key]
        if re.search(r"^(?:General )?Fuelling: (?!NIL\b|No\b|None\b)\S", source, re.I | re.M):
            conditions["has_hours"] = True
        record: FuelRecord = {
            "icao": icao, "name": None,
            "fuel_state": "available" if grades else ("nil" if nil else "unknown"),
            "avgas_grades": grades, "jet_a1": not uncertain and has_jet_a1(types),
            "conditions": conditions, "source_text": source,
            "amdt": fields.amdt,
        }
        if fields.effective_from:
            record["effective_from"] = fields.effective_from
        return record
