"""Austro Control bilingual AD 2 tables and compact aerodrome notes."""

import re

from avgasmap.providers.ad2 import Ad2Parser, FuelFields, chart_date, single


def _english_or_shared(row: str, label: str) -> str:
    # A value common to both languages (e.g. H24) may appear only once.
    values = re.split(rf"^{label}[ \t]*$", row, flags=re.M | re.I)
    if len(values) != 2:
        return ""
    return values[1].strip() or values[0].strip()


class AustrianParser(Ad2Parser):
    page_separator = "\n\f\n"

    def extract(self, icao: str, text: str) -> FuelFields:
        text = "\n".join(line.strip(" \t\r") for line in text.split("\n"))
        pages = [p for p in text.split("\f") if re.search(r"^Fuel types:", p, re.I | re.M)]
        if len(pages) != 1:
            return FuelFields()
        page = pages[0]
        if not re.search(rf"^{icao} AD 2-\d+\b", page, re.M):
            return FuelFields()
        heading = rf"^{icao} AD 2\.4 HANDLING SERVICES\b"
        block = single(heading + rf"(.*?)^{icao} AD 2\.5\b", text)
        if block:
            types = single(r"^FUEL/OIL TYPES\nFuel types: *(.+?)(?=\nOil types:|\n3\nBETANKUNG)", block)
        else:
            notes = single(r"^ANMERKUNGEN/REMARKS\b(.*)", page)
            types = single(r"^Fuel types: *([^\n]+)$", notes)
        if not types:
            return FuelFields()
        parts = ["Fuel types: " + types]
        if block:
            operations = single(rf"^{icao} AD 2\.3 OPERATIONAL HOURS\b(.*?)" + heading, text)
            hours = _english_or_shared(single(r"^8\nBETANKUNG\n(.*?)^9\nABFERTIGUNG\b", operations),
                                       "FUELLING")
            capacity = _english_or_shared(single(r"^3\nBETANKUNGSMÖGLICHKEITEN\n(.*?)^4\nENTEISUNG", block),
                                          "FUELLING FACILITIES/CAPACITY")
            if hours:
                parts.append("Fuelling: " + hours)
            if capacity:
                parts.append("Facilities: " + capacity)
        amdt = single(r"^(?:AIRAC )?AMDT (\d+)$", page)
        date = single(r"^(\d{2} [A-Z]{3} \d{4})$", page)
        return FuelFields(types, "\n".join(parts), amdt or None, chart_date(date) if date else None)


parser = AustrianParser("lo", "at", "Austria", "Austro Control (Austria)")
