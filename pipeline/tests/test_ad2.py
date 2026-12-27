"""Synthetic AD 2 layouts; no third-party documents or fuel claims."""

import pytest

from avgasmap import providers, schema
from avgasmap.providers import eb, ed, el, li, lo, ls
from avgasmap.providers.le import parser
from tests.fixtures import CHARTS, ad2


def test_german_service_rows_and_fuel_page_amendment():
    text = CHARTS["ed"]["EDXX"].replace("0800-1600", "0800 (0700) – 1600 (1500)")
    record = ed.parser.parse_text("EDXX", text)
    assert record["avgas_grades"] == ["100LL"] and record["jet_a1"]
    assert record["amdt"] == "05/26" and record["effective_from"] == "2026-05-14"
    assert record["conditions"]["ppr"] and record["conditions"]["self_service"]
    assert record["conditions"]["has_hours"]
    assert "W80" not in record["source_text"] and "H24" not in record["source_text"]
    assert not ed.parser.parse_text("EDYY", text)["avgas_grades"]


def test_document_pages_use_actual_rows_and_skip_ambiguous_hits():
    from avgasmap.providers.ad2 import source_pages

    pages = ["AD 2.4 Heading only\n8\nFuelling\n", "2\nFuel types\n100 LL\nOil types\nNIL",
             "3\nFuelling facilities and capacity\nPump", "AD 2.20\nAerodrome strictly PPR"]
    assert source_pages(pages, "Aerodrome access: PPR") == {
        "fuel": 2, "hours": 1, "facilities": 3, "restrictions": 4,
    }
    assert "fuel" not in source_pages(pages + ["Fuel types: JET A1"], "")


def test_german_fuel_remarks_qualify_general_hours_without_importing_oxygen_or_oils():
    text = CHARTS["ed"]["EDXX"].replace("0800-1600, other times PPR", "H24")
    text = text.replace("W80", "W80;\nCarnets accepted: Example Card")
    text = text.replace("EDXX AD 2.5", """7
Remarks
Oxygen not available.
AVGAS 100LL only available daily 0700 to 1900
local time.
During scheduled arrivals, the
refuelling service for General Aviation is delayed.
EDXX AD 2.5""")
    record = ed.parser.parse_text("EDXX", text)
    assert record["avgas_grades"] == ["100LL"] and record["jet_a1"]
    source = record["source_text"]
    assert "Oxygen" not in source and "W80" not in source
    assert source.index("0700 to 1900\nlocal time") < source.index("H24")
    assert "refuelling service for General Aviation is delayed" in source
    assert "fuel_card" in record["conditions"]["payment"]
    denied = ed.parser.parse_text("EDXX", text.replace("Carnets accepted: Example Card", "Carnets not accepted."))
    assert not denied["conditions"]["payment"]


@pytest.mark.parametrize("value,grades,jet", [
    ("100/130 / W80", ["100/130"], False),
    ("JET A1 / NIL", [], True),
    ("NIL / 100LL", [], False),
    ("MOGAS, F-34 / W80", [], False),
    ("AVGAS not available", [], False),
])
def test_german_oil_and_capacity_are_not_fuel_evidence(value, grades, jet):
    text = CHARTS["ed"]["EDXX"].replace("AVGAS 100 LL, Jet A1, F-34/ W80", value)
    record = ed.parser.parse_text("EDXX", text.replace("Self-service", "100LL tank"))
    assert record["avgas_grades"] == grades and record["jet_a1"] == jet


def test_austria_bilingual_and_shared_values():
    text = CHARTS["lo"]["LOXX"]
    record = lo.parser.parse_text("LOXX", text)
    assert record["avgas_grades"] == ["100LL"] and record["conditions"]["on_request"]
    assert record["conditions"]["payment"] == ["card"]
    assert record["amdt"] == "123" and record["effective_from"] == "2026-02-19"
    text = text.replace("Auf Anfrage\nFUELLING\nO/R", "H24\nFUELLING")
    text = text.replace("Fuel types: AVGAS 100LL", "Fuel types: JET A1")
    jet_only = lo.parser.parse_text("LOXX", text)
    assert jet_only["jet_a1"] and not jet_only["avgas_grades"]
    assert "Fuelling: H24" in jet_only["source_text"]
    assert not lo.parser.parse_text("LOYY", text)["avgas_grades"]


def test_compact_austrian_notes_do_not_import_unrelated_conditions():
    text = """LOXX AD 2-1
26 DEC 2025
AMDT 348
\f
LOXX AD 2-2
27 NOV 2025
AIRAC AMDT 303
ANMERKUNGEN/REMARKS
Notes:
Fuel types: AVGAS 100LL, JET A1
Customs O/R"""
    record = lo.parser.parse_text("LOXX", text)
    assert record["avgas_grades"] == ["100LL"] and record["jet_a1"]
    assert not record["conditions"]["on_request"]
    assert record["amdt"] == "303" and record["effective_from"] == "2025-11-27"
    blank = lo.parser.parse_text("LOXX", text.replace("Fuel types:", "Other:"))
    assert blank["fuel_state"] == "unknown"


@pytest.mark.parametrize("provider,icao,other", [
    (ed.parser, "EDXX", "ETXX"), (lo.parser, "LOXX", "EDXX"),
])
def test_copied_civil_ad2_pdf_end_to_end(tmp_path, provider, icao, other):
    import pymupdf
    from avgasmap.retrieval import CopiedCharts

    for code in (icao, other):
        folder = tmp_path / provider.source.directory / f"{code} - Example" / "Airport"
        folder.mkdir(parents=True)
        (folder / f"AD 2 {code} ADC.pdf").touch()
        with pymupdf.open() as pdf:
            for page in CHARTS[provider.code][icao].split("\f"):
                pdf.new_page().insert_text((40, 45), page, fontsize=10)
            pdf.save(folder / f"AD 2 {code}.pdf")
    paths, missing = CopiedCharts(tmp_path).select(provider)
    assert list(paths) == [icao] and not missing
    record = provider.parse(icao, paths[icao])
    schema.validate_fuel_record(record)
    assert record["avgas_grades"] == ["100LL"] and record["amdt"]
    assert record["source_pages"]["fuel"] == (2 if icao == "EDXX" else 1)


def test_shared_directory_preserves_luxembourg_identity_and_omitted_fuel(tmp_path):
    from avgasmap.retrieval import CopiedCharts

    for icao in ("EBXX", "ELXX"):
        folder = tmp_path / "Belgium" / f"{icao} - Example" / "Airport"
        folder.mkdir(parents=True)
        (folder / f"AD 2 {icao}.pdf").touch()
    assert list(CopiedCharts(tmp_path).select(el.parser)[0]) == ["ELXX"]
    assert list(CopiedCharts(tmp_path).select(eb.parser)[0]) == ["EBXX"]
    text = "AD 2.PVT-ELXX-1\nIntentionally blank: AD-2.4\nELXX AD 2.12 Runways"
    assert el.parser.parse_text("ELXX", text)["fuel_state"] == "unknown"


def test_luxembourg_omission_requires_both_readable_charts():
    records = {}
    for icao in ("ELNT", "ELUS"):
        text = f"AD 2.PVT-{icao}-1\nIntentionally left blank: AD-2.3, AD-2.4, AD-2.5"
        records[icao] = el.parser.parse_text(icao, text)
    assert el.parser.confirmed_empty(records)
    assert not el.parser.confirmed_empty({"ELNT": records["ELNT"]})
    records["ELUS"] = el.parser.parse_text("ELUS", "")
    assert not el.parser.confirmed_empty(records)


def _luxembourg_chart(fuel):
    return f"""AIP Belgium and Luxembourg
AD 2.ELLX-1
ELLX AD 2.3 Operational Hours
8
Fuelling
H24
9
Handling
PPR
AMDT 002/2026
19-FEB-2026
AD 2.ELLX-2
ELLX AD 2.4 Handling Services and Facilities
ELLX AD 2.5 Passenger Facilities
ELLX AD 2.6 Rescue and Fire Fighting Services
2
Fuel types
{fuel}
Oil types
INFO not AVBL
3
Fuelling facilities and capacity
Fuel truck and self-service
4
De-icing facilities
On request
14-MAY-2026
14-MAY-2026
AMDT 005/2026
AD 2.ELLX-3
24-DEC-2026
AMDT 013/2026"""


def test_joint_aip_unnumbered_oil_keeps_fuel_and_only_its_conditions():
    chart = _luxembourg_chart("AVGAS 100 LL, JET A-1")
    record = el.parser.parse_text("ELLX", chart)
    assert record["avgas_grades"] == ["100LL"] and record["jet_a1"]
    assert "H24" in record["source_text"] and "Fuel truck" in record["source_text"]
    assert record["amdt"] == "005/2026" and record["effective_from"] == "2026-05-14"
    assert record["conditions"]["self_service"] and record["conditions"]["has_hours"]
    assert not record["conditions"]["ppr"] and not record["conditions"]["on_request"]
    assert not el.parser.parse_text("ELNT", chart)["avgas_grades"]
    assert not el.parser.parse_text("ELLX", chart + chart)["avgas_grades"]


@pytest.mark.parametrize("value", ["", "JET A1", "NIL", "Unknown"])
def test_luxembourg_third_chart_does_not_bypass_guard(value):
    records = {i: el.parser.parse_text(i, f"AD 2.PVT-{i}-1\nIntentionally left blank: AD-2.4")
               for i in ("ELNT", "ELUS")}
    chart = _luxembourg_chart(value).replace("Fuel truck", "AVGAS 100 LL truck")
    records["ELLX"] = el.parser.parse_text("ELLX", chart)
    assert not records["ELLX"]["avgas_grades"]
    assert not el.parser.confirmed_empty(records)


def test_belgian_split_table_uses_only_positive_pump_evidence():
    chart = """AD 2.PVT-EBXX-1
EBXX AD 2.4 Handling
The use of the aerodrome is subject to prior permission.
2
Fuel types
AVGAS 100 LL and JET A1
Oil types
On request
AMDT 003/2026
19-MAR-2026
EBXX AD 2.12 Runways
3
Fuelling facilities and capacity
UL 91: 1 fixed pump / self service
100/130: 0 pumps
Cash or card
4
De-icing facilities"""
    record = eb.parser.parse_text("EBXX", chart)
    assert record["avgas_grades"] == ["100LL", "UL91"] and record["jet_a1"]
    assert record["effective_from"] == "2026-03-19"
    flags = record["conditions"]
    assert flags["self_service"] and flags["ppr"] and not flags["on_request"]
    assert flags["payment"] == ["cash", "card"]
    nil = eb.parser.parse_text("EBXX", chart.replace("AVGAS 100 LL and JET A1", "NIL"))
    assert nil["fuel_state"] == "nil" and not nil["avgas_grades"]


def test_belgian_wrapped_permission_and_payment_beyond_pumps():
    chart = """AD 2.PVT-EBXX-1
EBXX AD 2.4 Handling
PPR: ops@example.org
8
Remarks
PPR: The use of the aerodrome is subject to prior permission by phone 1
HR before arrival.
Signal square: other details.
1
Cargo-handling facilities
2
Fuel types
AVGAS 100 LL, Jet A1
Oil types
On request
3
Fuelling facilities and capacity
4
De-icing facilities
7
Remarks
Payment: fuel and landing fees by card.
AIRAC AMDT 002/2026
19-FEB-2026
AD 2.PVT-EBXX-2
EBXX AD 2.20 Local Aerodrome Regulations
Jet aircraft operations not allowed.
EBXX AD 2.21 Noise
AMDT 005/2026
14-MAY-2026"""
    chart = chart.replace("arrival.\n", "arrival.  \n")
    record = eb.parser.parse_text("EBXX", chart)
    assert record["amdt"] == "002/2026" and record["effective_from"] == "2026-02-19"
    assert "HR before arrival." in record["source_text"]
    assert "Signal square" not in record["source_text"]
    assert record["conditions"]["email"] == "ops@example.org"
    assert record["conditions"]["payment"] == ["card"]
    assert record["conditions"]["ppr"] and not record["conditions"]["on_request"]
    assert "Jet aircraft operations not allowed" in record["source_text"] and record["jet_a1"]
    blank = chart.replace("AVGAS 100 LL, Jet A1\n", "")
    assert eb.parser.parse_text("EBXX", blank)["fuel_state"] == "unknown"


def test_belgian_access_from_local_rules_and_website_continuation():
    chart = """AD 2.PVT-EBXX-1
EBXX AD 2.4 Handling
Website
www.example.org
8
Remarks
1
Cargo-handling facilities
2
Fuel types
100 LL
Oil types
NIL
3
Fuelling facilities and capacity
4
De-icing facilities
EBXX AD 2.20 Local Aerodrome Regulations
Aerodrome strictly PPR (call before flight).
EBXX AD 2.21 Noise"""
    record = eb.parser.parse_text("EBXX", chart)
    assert record["conditions"]["ppr"] and record["conditions"]["website"] is None
    chart = chart.replace("8\nRemarks", "8\nRemarks\nThe use of the aerodrome is subject to prior "
                          "permission. All PPR\nrequests via the website.")
    record = eb.parser.parse_text("EBXX", chart)
    assert record["conditions"]["website"] == "www.example.org"
    assert "requests via the website." in record["source_text"]


def test_swiss_fuel_and_truck_hours_exclude_other_services():
    chart = """LSXX AD 2.3
8
Fuelling
Self-service 0730-1700
JET A1 after hours O/R
Charging station for electric aircraft
TEL +41 121 123 456
9
Handling
PPR
LSXX AD 2.4
2
Fuel/oil types
Jet A1, AVGAS 100 LL
NIL
3
Fuelling facilities/capacity
1 tank (see LSXX AD 2.20)
4
De-icing facilities
AMDT 006 2026
11 JUN 2026
LSXX AD 2.5
6.
Fuelling
6.1
Self-service tank
Read the pump notice
7.
De-icing"""
    record = ls.parser.parse_text("LSXX", chart)
    assert record["avgas_grades"] == ["100LL"] and record["jet_a1"]
    assert record["effective_from"] == "2026-06-11"
    assert "Read the pump notice" in record["source_text"]
    assert "Charging" not in record["source_text"]
    flags = record["conditions"]
    assert flags["has_hours"] and flags["self_service"] and flags["on_request"]
    assert not flags["ppr"] and flags["phone"] is None
    jet = ls.parser.parse_text("LSXX", chart.replace("Jet A1, AVGAS 100 LL\nNIL", "Jet A1\n100LL"))
    assert jet["jet_a1"] and not jet["avgas_grades"]


def test_swiss_headings_can_precede_rows_with_no_separate_oil_line():
    chart = """LSXX AD 2.3
LSXX AD 2.4
LSXX AD 2.5
8
Fuelling
H24 except at night
9
Handling
PPR
2
Fuel/oil types
JET A1, AVGAS 100LL, no defuelling available
3
Fuelling facilities/capacity
JET A1 23 000 litres
4
De-icing
AMDT 006 2026
11 JUN 2026"""
    record = ls.parser.parse_text("LSXX", chart)
    assert record["avgas_grades"] == ["100LL"] and record["jet_a1"]
    assert "no defuelling" in record["source_text"] and "except at night" in record["source_text"]
    assert record["conditions"]["phone"] is None
    oil = chart.replace("JET A1, AVGAS 100LL, no defuelling available", "Jet A1 / BP turbine oil")
    jet = ls.parser.parse_text("LSXX", oil)
    assert jet["jet_a1"] and not jet["avgas_grades"] and not jet["conditions"]["brand"]


def test_italian_bilingual_rows_and_page_dates():
    chart = """AIRAC effective date 06 AUG 2026
(A08/26)
LIXX AD 2.3 OPERATIONAL HOURS
8
Rifornimento
0800-1700
Fuelling
LIXX AD 2.4 SERVIZI
AIRAC effective date 15 MAY 2025
(A05/25)
LIXX AD 2.4 HANDLING SERVICES AND FACILITIES
2
Tipi di carburante/Olio
JET A1, AVGAS 100/130 / NIL
Fuel/Oil types
3
Capacità di rifornimento
NIL
Fuelling capacity
7
Note
Remarks
1. AVGAS by request before SS
2. Parking PPR
LIXX AD 2.5 SERVIZI"""
    record = li.parser.parse_text("LIXX", chart)
    assert record["avgas_grades"] == ["100/130"] and record["jet_a1"]
    assert record["effective_from"] == "2026-08-06" and record["amdt"] == "A05/25"
    assert "0800-1700" in record["source_text"] and "before SS" in record["source_text"]
    assert "Parking" not in record["source_text"]
    nil = li.parser.parse_text("LIXX", chart.replace("JET A1, AVGAS 100/130 / NIL", "NIL / 100LL"))
    assert nil["fuel_state"] == "nil" and not nil["avgas_grades"]

    translated = chart.replace("Fuelling\nLIXX", """Fuelling
THU-SUN 0800-1700
9
Handling
12
Remarks
1. Fuelling not available on Monday, Tuesday and Wednesday.
2. Customs PPR
LIXX""").replace("1. AVGAS by request before SS", "Other fuel type available: UL91")
    record = li.parser.parse_text("LIXX", translated)
    assert record["avgas_grades"] == ["UL91", "100/130"]
    assert "THU-SUN" in record["source_text"] and "Monday" in record["source_text"]
    assert "Customs" not in record["source_text"]


def test_spanish_supplier_after_ramp_agents_and_ordinary_amendment():
    notes = """(1) Tax ID required for refuelling.
Ramp agents:
TEL: +34-900 111 111
Fuelling agents:
TEL: +34-900 222 222
Catering service: unrelated@example.org"""
    text = ad2("LEXX", "100LL (1)", remarks=notes).replace("AIRAC AMDT 01/26", "29-OCT-26\nAMDT 412/26")
    record = parser.parse_text("LEXX", text)
    assert record["effective_from"] == "2026-10-29" and record["amdt"] == "412/26"
    assert record["conditions"]["phone"] == "+34-900 222 222"
    assert record["conditions"]["email"] is None
    assert "Tax ID" in record["source_text"] and "Ramp agents" not in record["source_text"]


def test_avgas_denial_does_not_hide_explicit_jet_only_supply():
    record = parser.parse_text("LEXX", ad2("LEXX", "JET A1", remarks="AVGAS not available"))
    assert record["jet_a1"] and record["avgas_grades"] == []
    assert record["fuel_state"] == "unknown"


def test_grade_specific_contact_takes_precedence_over_truck_contact():
    hours = "JET A1\nTEL +39 000 111 1111\n100LL (AVGAS)\nPrior request\nTEL +39\n000 222 2222"
    record = parser.parse_text("LEXX", ad2("LEXX", "100LL, JET A1", hours))
    assert record["conditions"]["phone"] == "+39 000 222 2222"
    assert "000 111 1111" in record["source_text"]


def test_scoped_fuel_notes_and_hours():
    text = ad2("LEXX", "AVGAS 100LL, JET A-1 (1)", "30 MIN before closing (4)",
               "(1) Fuel: SHELL card\nTEL: +34-900 000 000\n(2) Ramp agent: other@example.org")
    text = text.replace("11 Remarks\nNIL", "11 Remarks\n(3) Customs only\n(4) Fuelling PPR 24 HR")
    text = text.replace("3 Oil types\nNIL", "3 Oil types\nOn request")
    text = text.replace("2 Fuel types", "2\nFuel types")
    rec = parser.parse_text("LEXX", "WEF 26-NOV-26_<-_\n" + text)
    schema.validate_fuel_record(rec)
    assert rec["effective_from"] == "2026-11-26"
    assert rec["amdt"] == "01/26"
    assert rec["avgas_grades"] == ["100LL"] and rec["jet_a1"]
    assert rec["conditions"]["ppr"] and rec["conditions"]["has_hours"]
    assert not rec["conditions"]["on_request"]
    assert rec["conditions"]["brand"] == "SHELL"
    assert rec["conditions"]["phone"] == "+34-900 000 000"
    assert rec["conditions"]["email"] is None
    assert "30 MIN" in rec["source_text"] and "Customs" not in rec["source_text"]


@pytest.mark.parametrize("fuel,state,jet", [
    ("NIL", "nil", False), ("JET A-1", "unknown", True),
    ("No AVGAS", "unknown", False), ("100LL not available", "unknown", False),
    ("F34, JP8", "unknown", False),
])
def test_only_explicit_fuel_types_count(fuel, state, jet):
    rec = parser.parse_text("LEXX", ad2("LEXX", fuel).replace("Pump", "100LL tank"))
    assert (rec["fuel_state"], rec["avgas_grades"], rec["jet_a1"]) == (state, [], jet)
    assert not rec["conditions"]["ppr"]  # handling, not fuelling


def test_missing_wrong_or_ambiguous_section_is_unknown():
    text = ad2("LEXX", "100LL")
    for chart in ("", text.replace("LEXX", "LEYY"), text + text,
                  text.replace("Oil types", "Unknown"), text.replace("AD 2.5", "AD 2.7"),
                  ad2("LEXX", "100LL", remarks="AVGAS not available")):
        assert parser.parse_text("LEXX", chart)["fuel_state"] == "unknown"


def test_preview_reparse_restricts_icao_and_uses_real_pdf_converter(tmp_path):
    import pymupdf

    with pymupdf.open() as doc:
        page = doc.new_page()
        page.insert_text((50, 50), ad2("LEXX", "100 LL / Jet A1"))
        doc.save(tmp_path / "LEXX.pdf")
    for other in ("GCXX", "GEXX", "EDXX", "LE12", "LSXX"):
        (tmp_path / f"{other}.pdf").touch()
    assert list(parser.chart_paths(str(tmp_path))) == ["LEXX"]
    record = parser.parse("LEXX", str(tmp_path / "LEXX.pdf"), str(tmp_path))
    assert record["avgas_grades"] == ["100LL"] and record["jet_a1"]
    assert "Fuel types" in (tmp_path / "LEXX.md").read_text()


def test_preview_provider_uses_only_its_own_ad2(tmp_path):
    from avgasmap import retrieval
    from tests.test_retrieval import MockWebDav

    providers.ensure_loaded()
    directory = "Spain/LEXX - Test/Airport"
    client = MockWebDav({
        "Spain": ["LEXX - Test/", "GCXX - Canary/", "GEXX - Other/"],
        directory: ["AD 2 LEXX ADC.pdf", "AD 2 LEYY.pdf", "AD 2 LEXX.pdf"],
    }, {f"{directory}/AD 2 LEXX.pdf": b"%PDF-test"})
    results = retrieval.retrieve(parser, str(tmp_path), client)
    assert [(r.icao, r.outcome) for r in results] == [("LEXX", "downloaded")]
    assert client.download_calls == [f"{directory}/AD 2 LEXX.pdf"]
