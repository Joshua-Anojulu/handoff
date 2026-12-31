"""The page runs the checker's own files in the browser. These tests keep the
two together without needing a browser."""
from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from core.page import check

ROOT = Path(__file__).resolve().parent.parent
HTML = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
NOTES = json.loads((ROOT / "web" / "data.json").read_text(encoding="utf-8"))["notes"]


def imported(module: str, seen: set[str]) -> set[str]:
    """Every file of core/ that this one needs, directly or not."""
    if module not in seen:
        seen.add(module)
        source = (ROOT / "core" / f"{module}.py").read_text(encoding="utf-8")
        for name in re.findall(r"^\s*from \.(\w+) import", source, re.M):
            imported(name, seen)
    return seen


def test_the_page_loads_every_file_the_checker_needs():
    listed = re.search(r"const MODULES = \[(.*?)\]", HTML, re.S).group(1)
    assert set(re.findall(r"'(\w+)'", listed)) == imported("page", set())


def test_the_checker_needs_nothing_the_browser_does_not_have():
    for module in imported("page", set()):
        source = (ROOT / "core" / f"{module}.py").read_text(encoding="utf-8")
        outside = set(re.findall(r"^\s*(?:import|from) (\w+)", source, re.M))
        assert outside <= {"__future__", "re", "collections", "dataclasses", "functools", "pathlib"}, module


def test_all_fifteen_notes_are_there_and_the_first_thing_shown_is_a_catch():
    assert len(NOTES) == 15
    first, = [rows[0] for name, rows in list(NOTES[0]["slips"].items())[:1]]
    assert [finding["message"] for finding in first["findings"]] == [
        "The dose for insulin glargine changed from 18 to 36."]


@pytest.mark.parametrize("note", NOTES, ids=[note["id"] for note in NOTES])
def test_every_example_says_what_the_checker_says(note):
    assert note["findings"] == json.loads(json.dumps(check(note["original"], note["rewrite"])["findings"]))
    for name, rows in note["slips"].items():
        row, (start, end) = rows[0], rows[0]["at"]
        text = note["rewrite"][:start] + row["new"] + note["rewrite"][end:]
        found = json.loads(json.dumps(check(note["original"], text)["findings"]))
        assert found == row["findings"], name
        assert bool(found) != (name == "One it misses")


def test_one_softened_heading_is_one_remark():
    note = "Call 911 for:\n- Chest pain\n- Fainting\n"
    finding, = check(note, note.replace("911", "the office"))["findings"]
    assert finding["count"] == 2 and finding["now"] == ["Chest pain", "Fainting"]
    assert finding["message"] == (
        'The action for the warning signs "chest pain" and "fainting" changed from "go to the '
        'emergency room or call 911" to "call at some point". That is less than the original asks for.')


def test_a_dropped_line_that_took_several_things_with_it_is_one_remark():
    note = "- Ibuprofen 600 mg PO q6h for 72 hours, then PRN. Take with food.\n"
    gone, changed = check(note, "- Ibuprofen: take it only if you need it.\n")["findings"]
    assert gone["count"] == 1
    assert gone["message"] == ("For ibuprofen, the dose (600 mg), the number of days (3), "
                               "the later schedule (as needed) and the rule (take with food) are gone.")
    assert changed["message"] == (
        'The schedule for ibuprofen changed from "every 6 hours" to "as needed".')


def test_a_dose_without_its_unit_is_not_two_things():
    finding, = check("- Senna 8.6 mg PO BID.", "- Take senna by mouth twice a day.")["findings"]
    assert finding["message"] == "For senna, the dose (8.6 mg) is gone."


def test_eight_tablets_are_more_than_one():
    note = "- Oxycodone 5 mg PO q6h PRN. Do not exceed 8 tablets in 24 hours."
    finding, = check(note, "- Oxycodone 5 mg PO q6h PRN.")["findings"]
    assert finding["message"] == "The daily limit for oxycodone is gone. It was 8 tablets."
