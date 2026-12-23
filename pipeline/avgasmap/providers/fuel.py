"""Fuel tokens shared by parsers after isolating affirmative fuel values."""

import re

_GRADES = {
    "100LL": re.compile(r"\b100\s*LL\b", re.I),
    "UL91": re.compile(r"\b(?:UL\s*91|91\s*UL)\b", re.I),
    "100/130": re.compile(r"\b100\s*/\s*130\b"),
}


def avgas_grades(value: str) -> list[str]:
    grades = [grade for grade, pattern in _GRADES.items() if pattern.search(value)]
    if not grades and re.search(r"\bAVGAS\b", value, re.I):
        return ["AVGAS"]
    return grades


def has_jet_a1(value: str) -> bool:
    return bool(re.search(r"\bJET\s*A\s*[-‐‑–]?\s*1\b", value, re.I))
