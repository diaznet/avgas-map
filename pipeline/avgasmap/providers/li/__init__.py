"""ENAV bilingual rows: the value lies between Italian and English labels."""

import re

from avgasmap.providers.ad2 import Ad2Parser, FuelFields, chart_date, single


def _fuel_notes(section: str) -> list[str]:
    remarks = single(r"^Remarks\s+(.+)\Z", section)
    remarks = re.split(r"^(?:AIP - Italia|AD 2 LI[A-Z]{2} 1 - \d+)$", remarks, maxsplit=1, flags=re.M)[0]
    notes = re.split(r"(?=^\d+[.)]\s+)", remarks, flags=re.M)
    return [note.strip() for note in notes
            if re.search(r"\b(?:(?:re)?fuel\w*|AVGAS|100\s*LL|JET A-?1)\b", note, re.I)]


class ItalianParser(Ad2Parser):
    def extract(self, icao: str, text: str) -> FuelFields:
        if not re.search(r"^Tipi di carburante", text, re.I | re.M):
            return super().extract(icao, text)
        heading = rf"^{icao} AD 2\.4 HANDLING SERVICES AND FACILITIES"
        block = single(heading + rf"\s+(.*?)^{icao} AD 2\.5\b", text)
        combined = single(r"^2\s+Tipi di carburante/Olio\s+(.+?)\s+Fuel/Oil types\b", block)
        # Split only the fuel/oil separator, not the grade 100/130.
        values = re.split(r"\s+/\s+", combined)
        if len(values) != 2 or "\n" in values[0]:
            return FuelFields()
        types = values[0]
        parts = ["Fuel types: " + types]
        capacity = single(r"^Fuelling capacity[ \t]*\n(.*?)^4\s+Sistema de-icing\b", block)
        if not capacity:
            capacity = single(r"^3\s+Capacità di rifornimento\s+(.+?)\s+Fuelling capacity\b", block)
        if capacity and capacity != "NIL":
            parts.append("Fuelling capacity: " + capacity)
        parts.extend(_fuel_notes(block))
        before = re.split(heading, text, maxsplit=1, flags=re.M)[0]
        operations = single(rf"^{icao} AD 2\.3 OPERATIONAL HOURS\b(.*?)(?=^{icao} AD 2\.4\b|\Z)", before)
        hours = single(r"^Fuelling[ \t]*\n(.*?)^9\s+Handling\b", operations)
        if not hours:
            hours = single(r"^8\s+Rifornimento\s+(.+?)\s+Fuelling\b", operations)
        if hours:
            parts.append("Fuelling hours: " + hours)
        parts.extend(_fuel_notes(operations))
        amendments = re.findall(r"^\((A\d+/\d+)\)", before, re.M)
        dates = re.findall(r"^AIRAC effective date (\d{2} [A-Z]{3} \d{4})", before, re.M)
        effective = max((chart_date(d) for d in dates[-2:]), default=None)
        extra = single(r"^Other fuel type available: *(UL *91|100 *LL|100/130)[. ]*$", "\n".join(parts))
        return FuelFields(types, "\n".join(parts), amendments[-1] if amendments else None, effective, extra)


parser = ItalianParser("li", "it", "Italy", "ENAV (Italy)")
