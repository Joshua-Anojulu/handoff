"""The test has to be worth something too."""
from __future__ import annotations

import re
from pathlib import Path

from core import slips as module
from core.slips import KIND_NAMES, WHOLE, instructions, sentences, slips

NOTE = """\
# note: example
# synthetic. 3 days in hospital.
DISCHARGE INSTRUCTIONS

You were admitted with a pulmonary embolism.

MEDICATIONS
1. Apixaban 10 mg PO BID for 7 days, then 5 mg PO BID. Do not miss a dose.

Call 911 for:
- Chest pain
- Fever over 101.5 F
"""


def by_kind(text: str) -> dict[str, list]:
    out: dict[str, list] = {}
    for slip in slips(text):
        out.setdefault(slip.kind, []).append(slip)
    return out


def test_it_never_asks_the_checker():
    """The whole point. A target chosen by the extractor cannot be one the
    extractor is unable to read."""
    source = Path(module.__file__).read_text(encoding="utf-8")
    imported = re.findall(r"^\s*(?:from|import)\s+(\S+)", source, re.M)
    assert set(imported) == {"__future__", "re", "dataclasses", "pathlib"}


def test_headings_history_and_file_headers_are_left_alone():
    broken = {slip.before for slip in slips(NOTE)}
    assert broken == {"Apixaban 10 mg PO BID for 7 days, then 5 mg PO BID.", "Do not miss a dose.",
                      "Call 911 for:", "Chest pain", "Fever over 101.5 F"}


def test_every_number_is_changed_once_but_not_911_or_the_list_marker():
    assert [slip.after for slip in by_kind(NOTE)["a number"]] == [
        "Apixaban 20 mg PO BID for 7 days, then 5 mg PO BID.",
        "Apixaban 10 mg PO BID for 14 days, then 5 mg PO BID.",
        "Apixaban 10 mg PO BID for 7 days, then 10 mg PO BID.",
        "Fever over 203 F"]


def test_one_slip_changes_one_thing():
    for slip in slips(NOTE):
        assert slip.text != NOTE
        if slip.kind != WHOLE:
            assert slip.text == NOTE.replace(slip.before, slip.after, 1)


def test_a_deleted_bullet_leaves_no_empty_bullet():
    text = next(s.text for s in by_kind(NOTE)[WHOLE] if s.before == "Chest pain")
    assert "Call 911 for:\n- Fever" in text


def test_every_instruction_in_every_text_is_deleted_once():
    data = Path(module.__file__).resolve().parent.parent / "data"
    for path in sorted(path for folder in ("notes", "rewrites", "letters")
                       for path in data.glob(f"{folder}/*.txt")):
        text = path.read_text(encoding="utf-8")
        deleted = [slip.before for slip in slips(text) if slip.kind == WHOLE]
        assert deleted == [text[a:b] for a, b in instructions(text)], path.name
        assert {slip.kind for slip in slips(text)} <= set(KIND_NAMES)


def test_the_list_of_explanations_has_no_strays():
    """A line that matches no sentence is a typo, and would turn an explanation
    into an instruction without anybody noticing."""
    data = Path(module.__file__).resolve().parent.parent / "data"
    known = {text[a:b] for folder in ("notes", "rewrites", "letters")
             for path in data.glob(f"{folder}/*.txt")
             for text in [path.read_text(encoding="utf-8")] for a, b in sentences(text)}
    assert module._not_instructions() <= known
