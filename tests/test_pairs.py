"""Single orders and plain versions of them (data/pairs). Every pair that comes out right today has to stay right."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from core.diff import diff
from core.extract import extract

PAIRS = Path(__file__).resolve().parent.parent / "data" / "pairs"
# What it still gets wrong: "faithful: " or "changed: " and the plain version. Whoever mends one takes it out.
STILL_WRONG = json.loads((PAIRS / "still_wrong.json").read_text(encoding="utf-8"))


def right(row: dict) -> bool:
    said = diff(extract(f"- {row['note']}"), extract(f"- {row['plain']}")).errors
    return bool(said) != (row["kind"] == "faithful")


@pytest.mark.parametrize("name", ["worked_on", "by_hand"])
def test_every_pair(name):
    rows = json.loads((PAIRS / f"{name}.json").read_text(encoding="utf-8"))
    wrong = [f"{row['kind']}: {row['plain']}" for row in rows if not right(row)]
    known = STILL_WRONG[name]
    assert [pair for pair in wrong if pair not in known] == [], "these came out right before"
    assert [pair for pair in known if pair not in wrong] == [], "these come out right now: take them out of still_wrong.json"
