"""Luxembourg shares the Belgian publication, but its charts may omit AD 2.4."""

import re

from avgasmap.interface import FuelRecord
from avgasmap.providers.eb import BelgianParser


class LuxembourgParser(BelgianParser):
    def parse_text(self, icao: str, text: str) -> FuelRecord:
        record = super().parse_text(icao, text)
        if (record["fuel_state"] == "unknown" and not record["source_text"]
                and re.search(rf"^AD 2\.PVT-{icao}-1\b", text, re.M)
                and re.search(r"intentionally left blank:\s*(?:AD-2\.\d+,\s*)*AD-2\.4\b", text, re.I)
                and not re.search(rf"^{icao} AD 2\.4\b", text, re.M)):
            record["fuel_section_omitted"] = True
        return record

    @staticmethod
    def confirmed_empty(records: dict[str, FuelRecord]) -> bool:
        return {"ELNT", "ELUS"} <= records.keys() and all(
            r.get("fuel_section_omitted", False) for r in records.values()
        )


parser = LuxembourgParser("el", "lu", "Belgium", "Belgium & Luxembourg AIP (Luxembourg)")
