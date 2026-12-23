"""France-specific AVGAS grade + fuel-state classification (deterministic).

Rules for the fuel portion of the VAC (see AGENTS.md, Chart extraction):
- Normalize grade wording to the closed vocabulary 100LL / UL91 / 100/130.
- Generic "AVGAS" counts without implying a specific grade.
- Exclude non-AVGAS: JET A1, military F18/F34/F35, lubricants (O###/H###).
- Jet A-1 is captured as a secondary boolean; it never affects AVGAS.
- NIL is read positionally against the FUEL value, not the lubricants value.

No LLM, pure regex/rules, so results are reproducible and auditable.
"""

from __future__ import annotations

import re

from avgasmap.providers.fuel import avgas_grades, has_jet_a1

# NIL as a standalone token (word-boundaried, case-insensitive).
_NIL = re.compile(r"\bNIL\b", re.IGNORECASE)

# The fuel value often precedes a lubricants/oil sub-field. French VACs use
# "Lubrifiants" (fuel first, then oil). We split on that so NIL can be read
# positionally against the fuel portion only.
_LUBRICANTS_SPLIT = re.compile(r"\bLubrifiants?\b|\bHuiles?\b", re.IGNORECASE)


def fuel_portion(avt: str) -> str:
    """Return the fuel part of an AVT block, excluding any lubricants sub-field."""
    m = _LUBRICANTS_SPLIT.search(avt)
    return avt[: m.start()] if m else avt


def find_avgas_grades(avt: str) -> list[str]:
    """Return normalized AVGAS grades found in the fuel portion, in canonical order.

    If no specific grade matches but a bare "AVGAS" token is present, return the
    generic ["AVGAS"] (the aerodrome offers AVGAS, grade unspecified).
    """
    return avgas_grades(fuel_portion(avt))


def is_nil_fuel(avt: str) -> bool:
    """True if the FUEL value is explicitly NIL (read positionally, not oil)."""
    return bool(_NIL.search(fuel_portion(avt)))


def classify(avt: str | None) -> tuple[str, list[str]]:
    """Classify an AVT block into (fuel_state, avgas_grades).

    - "" or None (AVT not found/parsed) -> ("unknown", [])
    - AVGAS grade present -> ("available", grades)
    - explicit NIL fuel and no grades -> ("nil", [])
    - fuel present but no AVGAS grade (e.g. only JET A1) -> ("nil"? no):
      this is "no AVGAS" but fuel exists; per the flight-safety framing an
      aerodrome only counts as available with an AVGAS grade, and it is not
      "nil" (fuel is not absent). We map "fuel-but-no-AVGAS" to "unknown" for
      AVGAS purposes is wrong too. We use: grades present -> available; explicit
      NIL -> nil; otherwise -> unknown (we cannot assert AVGAS availability).
    """
    if not avt or not avt.strip():
        return ("unknown", [])
    grades = find_avgas_grades(avt)
    if grades:
        return ("available", grades)
    if is_nil_fuel(avt):
        return ("nil", [])
    return ("unknown", [])
