"""Swiss AD 2 fuel/oil rows and separate truck and self-service hours."""

import re

from avgasmap.providers.ad2 import Ad2Parser, FuelFields, chart_date, single


class SwissParser(Ad2Parser):
    def extract(self, icao: str, text: str) -> FuelFields:
        # Swiss PDFs can place the headings for 2.4 through 2.7 together
        # before any of their table values. Use row boundaries, not 2.5.
        block = single(rf"^{icao} AD 2\.4\b(.*?)(?=^{icao} AD 2\.(?:8|9|1\d)\b|\Z)", text)
        if not re.search(r"^Fuel/oil types", block, re.I | re.M):
            return super().extract(icao, text)
        row = single(r"^2\s+Fuel/oil types[ \t]*\n([^\n]+)\n(?:[^\n]+\n)?3\s+Fuelling\b", block)
        if not row:
            return FuelFields()
        fuel = re.split(r"\s+/\s+(?=[^\n]*\boil\b)", row, maxsplit=1, flags=re.I)[0]
        types = re.sub(r",\s*no defuelling available\b", "", fuel, flags=re.I)
        pumps = single(r"^3\s+Fuelling facilities/capacity\s+(.+?)(?=^4\s+De-icing|^(?:REISSUE )?AMDT )", block)
        operations = single(rf"^{icao} AD 2\.3\b(.*?)^2\s+Fuel/oil types\b", text)
        hours = single(r"^8\s+Fuelling\s+(.+?)^9\s+Handling\b", operations)
        parts = ["Fuel/oil types: " + fuel]
        for label, value in (("Fuelling", hours), ("Facilities", pumps)):
            value = re.split(r"^Charging station\b", value, flags=re.M | re.I)[0].strip()
            if value:
                parts.append(f"{label}: {value}")
        if f"{icao} AD 2.20" in pumps:
            rules = single(r"^\d+\.\s+Fuelling\s+(\d+\.1\s+Self-service tank\b.*?)^\d+\.\s+De-icing", text)
            if rules:
                parts.append("AD 2.20: " + rules)
        fuel_page = re.split(r"^2\s+Fuel/oil types\b", block, maxsplit=1, flags=re.M | re.I)[1]
        amdt = re.search(r"\bAMDT (\d+ \d{4})\s+(\d{2} [A-Z]{3} \d{4})", fuel_page)
        return FuelFields(types, "\n".join(parts), amdt[1] if amdt else None,
                          chart_date(amdt[2]) if amdt else None)


parser = SwissParser("ls", "ch", "Switzerland", "Swiss AIP (skyguide)")
