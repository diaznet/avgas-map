"""DFS civil AD 2: a combined fuel/oil row followed by dispensing facilities."""

import re

from avgasmap.providers.ad2 import Ad2Parser, FuelFields, chart_date, single


class GermanParser(Ad2Parser):
    page_separator = "\n\f\n"

    def extract(self, icao: str, text: str) -> FuelFields:
        heading = rf"^{icao} AD 2\.4\s+Handling services and facilities\b"
        pages = [p for p in text.split("\f") if re.search(heading, p, re.I | re.M)]
        if len(pages) != 1:
            return FuelFields()
        page = pages[0]
        section = single(heading + rf"(.*?)(?=^{icao} AD 2\.5\b|\Z)", page)
        row = single(r"^2\s+Fuel/oil types\s+(.+?)^3\s+Fuelling facilities/capacity\b", section)
        if not row:
            return FuelFields()
        # DFS separates oils with a slash, sometimes directly after F-34.
        types = re.split(r"(?<!100)/|/(?!130\b)", row, maxsplit=1)[0].strip()
        parts = ["Fuel types: " + types]
        cards = single(r"^(Carnets? accepted:[^\n]+)", row)
        if cards:
            parts.append(cards)
        # General service may be H24 while AVGAS has a narrower window.
        remarks = single(r"^7\s+Remarks\b(.*)", section)
        for note in re.split(r"(?<=[.!?])\s+", remarks):
            if re.search(r"\b(?:AVGAS|100\s*LL|UL\s*91|Jet A\s*1|(?:re)?fuelling)\b", note, re.I):
                parts.append("Fuel remarks: " + note.strip())
        facilities = single(r"^3\s+Fuelling facilities/capacity\s+(.+?)^4\s+De-icing\b", section)
        if facilities:
            parts.append("Facilities: " + facilities)
        operations = single(rf"^{icao} AD 2\.3\s+Operational hours\b(.*?)" + heading, text)
        hours = single(r"^8\s+Fuelling\s+(.+?)^9\s+Handling\b", operations)
        if hours:
            parts.append("General fuelling: " + hours)
        amdt = single(r"\bAMDT\s+(\d{1,2}/\d{2,4})\b", page)
        date = single(r"^(\d{2} [A-Z]{3} \d{4})[ \t]*$", page)
        return FuelFields(types, "\n".join(parts), amdt or None, chart_date(date) if date else None)


parser = GermanParser("ed", "de", "Germany", "DFS (Germany)")
