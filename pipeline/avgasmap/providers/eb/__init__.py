"""Belgian private aerodromes: section headings can precede unrelated rows."""

import re

from avgasmap.providers.ad2 import Ad2Parser, FuelFields, chart_date, single


def _access_notes(icao: str, block: str, text: str) -> list[str]:
    # The administrative remarks can wrap mid-sentence. Stop before a new
    # numbered row or after the last sentence on the instruction's line.
    permission = single(
        r"^((?:PPR: *)?The use of the aerodrome is subject to prior permission"
        r"(?:(?!^\d+[ \t]*$).)*?\.)(?=[ \t]*$)", block,
    )
    notes = [permission] if permission else []
    if permission:
        contact = single(r"^(PPR: *[\w.+-]+@[\w.-]+)[ \t]*$", block)
        if contact:
            notes.append(contact)
        if "via the website" in permission.lower():
            website = single(r"^Website\s+((?:www\.|https?://)\S+)", block)
            if website:
                notes.append(website)

    rules = single(rf"^{icao} AD 2\.20\b(.*?)(?=^{icao} AD 2\.\d+|^RWY\b|\Z)", text)
    notes.extend(re.findall(
        r"^(?:Aerodrome strictly PPR[^\n]*|Jet aircraft operations not allowed\."
        r"|Non-home based pilots:\n[^\n]*PPR form[^\n]*\nwww\.\S+)", rules, re.I | re.M,
    ))
    return notes


class BelgianParser(Ad2Parser):
    def extract(self, icao: str, text: str) -> FuelFields:
        if not re.search(rf"^AD 2\.PVT-{icao}-1\b", text, re.M):
            return super().extract(icao, text)
        block = single(rf"^{icao} AD 2\.4\b(.*?)(?=^4\s+De-icing facilities\b)", text)
        types = single(r"^2\s+Fuel types\s+(.+?)\s+Oil types\b", block)
        if not types:
            return FuelFields()
        pumps = single(r"^3\s+Fuelling facilities and capacity\s+(.+)\Z", block)
        # A dedicated grade-labelled pump is stronger evidence than an
        # incidental mention of a grade in a capacity or payment note.
        pump_grades = re.findall(
            r"^((?:AVGAS )?(?:UL\s*91|100\s*LL|100/130)):[ \t]*[1-9]\d* +(?:fixed )?pumps?"
            r"(?: *\/ *self[- ]service)?[ \t]*$",
            pumps, re.I | re.M,
        )
        after_types = re.split(r"^2\s+Fuel types\b", text, maxsplit=1, flags=re.I | re.M)[1]
        fuel_page = re.split(r"^AD 2\.PVT-", after_types, maxsplit=1, flags=re.M)[0]
        amdt = re.search(r"\bAMDT (\d+/\d{4})\s+(\d{2}-[A-Z]{3}-\d{4})", fuel_page)
        payment = single(r"^4\s+De-icing facilities\b.*?^7\s+Remarks\s+(Payment:[^\n]*\bfuel\b[^\n]*)",
                         after_types)
        parts = ["Fuel types: " + types, pumps, payment]
        access = _access_notes(icao, block, text)
        if access:
            parts.append("Aerodrome access:\n" + "\n".join(access))
        return FuelFields(types, "\n".join(filter(None, parts)), amdt[1] if amdt else None,
                          chart_date(amdt[2]) if amdt else None, "\n".join(pump_grades))


parser = BelgianParser("eb", "be", "Belgium", "AIM Belgium")
