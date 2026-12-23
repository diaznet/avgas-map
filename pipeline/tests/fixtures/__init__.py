"""Synthetic examples for local previews, not operational fuel claims."""

from tests.fixtures.lf.cases import CASES


def ad2(icao: str, fuel: str, hours: str = "HR AD", remarks: str = "NIL") -> str:
    return f"""AIRAC AMDT 01/26
{icao} AD 2.3 OPERATIONAL HOURS
7 Fuelling
{hours}
8 Handling
PPR
11 Remarks
NIL
{icao} AD 2.4 HANDLING SERVICES AND FACILITIES
2 Fuel types
{fuel}
3 Oil types
NIL
4 Refuelling capacity
Pump
5 De-icing
NIL
8 Remarks
{remarks}
{icao} AD 2.5 PASSENGER FACILITIES"""


CHARTS = {
    "lf": {icao: case["markdown"] for icao, case in CASES.items()},
    "ed": {"EDXX": """EDXX AD 2.3 Operational hours
8 Fuelling
0800-1600, other times PPR
9 Handling
H24
AMDT 01/26
\f
14 MAY 2026
EDXX AD 2.4 Handling services and facilities
2 Fuel/oil types
AVGAS 100 LL, Jet A1, F-34/ W80
3 Fuelling facilities/capacity
Self-service
4 De-icing
NIL
EDXX AD 2.5 Passenger facilities
AMDT 05/26"""},
    "lo": {"LOXX": """LOXX AD 2.3 OPERATIONAL HOURS
8
BETANKUNG
Auf Anfrage
FUELLING
O/R
9
ABFERTIGUNG
LOXX AD 2.4 HANDLING SERVICES AND FACILITIES
2
TREIBSTOFF/ÖLSORTEN
Treibstoffsorten: AVGAS 100LL
FUEL/OIL TYPES
Fuel types: AVGAS 100LL
Oil types: NIL
3
BETANKUNGSMÖGLICHKEITEN
Kartenzahlung
FUELLING FACILITIES/CAPACITY
Card payment
4
ENTEISUNG
LOXX AD 2.5 PASSENGER FACILITIES
LOXX AD 2-2
19 FEB 2026
AIRAC AMDT 123"""},
    "eb": {"EBXX": ad2("EBXX", "AVGAS 100 LL, JET A-1", "PPR 24 HR")},
    "el": {"ELXX": ad2("ELXX", "AVGAS", "On request")},
    "ls": {"LSXX": ad2("LSXX", "UL 91", "Self-service H24")},
    "li": {"LIXX": ad2("LIXX", "100/130", "0800-1700")},
    "le": {"LEXX": ad2("LEXX", "100LL, JET A-1 (1)", remarks="(1) Fuel: card only."),
           "LEYY": ad2("LEYY", "JET A-1")},
}