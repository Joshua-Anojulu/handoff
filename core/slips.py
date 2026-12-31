"""Slips planted without asking the checker what it can read.

`core/mutate.py` picks its targets from the facts the extractor found. An
instruction the extractor cannot read is therefore never broken, and a perfect
score there says nothing about it. That is how a potassium dose in mEq went
unread while the score stood at 204 out of 204.

This module looks at the text alone. It takes every sentence that tells the
patient something to do and makes every slip of eleven kinds that fits, one at
a time: every number doubled, every "not" dropped, every sentence deleted, and
so on. It never calls the extractor and never skips a case for being hard.

Two lists are made by hand, because no rule can make them: which sentences only
explain ("You were admitted with a pulmonary embolism"), in
`data/not_instructions.txt`, and which medicine or clinic is swapped for which.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

NOT_INSTRUCTIONS = (Path(__file__).resolve().parent.parent
                    / "data" / "not_instructions.txt")


@dataclass(frozen=True)
class Slip:
    kind: str
    before: str              # the instruction as it was
    after: str               # the same instruction with the slip, "" if deleted
    text: str                # the whole note with this one slip in it


# ---------------------------------------------------------------------------
# finding the instructions

_MARKER = re.compile(r"\s*(?:[-*]|\d+\.)\s+")
_BREAK = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])")


def sentences(text: str) -> list[tuple[int, int]]:
    """Start and end of every sentence, bullet and heading in the text."""
    out, position = [], 0
    for line in text.splitlines(keepends=True):
        body = line.rstrip()
        if body and not body.lstrip().startswith("#"):
            marker = _MARKER.match(body)
            start = marker.end() if marker else len(body) - len(body.lstrip())
            if not body.endswith(":"):
                for gap in _BREAK.finditer(body, start):
                    out.append((position + start, position + gap.start()))
                    start = gap.end()
            out.append((position + start, position + len(body)))
        position += len(line)
    return out


def _not_instructions() -> frozenset[str]:
    lines = NOT_INSTRUCTIONS.read_text(encoding="utf-8").splitlines()
    return frozenset(line.strip() for line in lines
                     if line.strip() and not line.startswith("#"))


def instructions(text: str) -> list[tuple[int, int]]:
    skip = _not_instructions()
    return [(a, b) for a, b in sentences(text) if text[a:b] not in skip]


# ---------------------------------------------------------------------------
# the eleven kinds
#
# Each rule takes one instruction and yields (start, end, replacement) inside it.

_NUMBER = re.compile(r"(?<![\d.])(?<![A-PR-Za-pr-z])\d+(?:\.\d+)?(?!\d)")


def _number(s: str):
    for m in _NUMBER.finditer(s):
        if m.group() == "911":
            continue
        doubled = float(m.group()) * 2
        yield m.start(), m.end(), f"{doubled:g}"


def _table(rules: list[tuple[str, str]], flags: int = re.I):
    """A rule that swaps whatever the table names, keeping capitals."""
    regex = re.compile("|".join(f"(?P<r{i}>{pattern})"
                                for i, (pattern, _) in enumerate(rules)), flags)

    def rule(s: str):
        for m in regex.finditer(s):
            new = rules[int(m.lastgroup[1:])][1]
            old = m.group()
            if old.isupper() and len(old) > 4:
                new = new.upper()
            elif old[:1].isupper() and not old.isupper():
                new = new[:1].upper() + new[1:]
            yield m.start(), m.end(), new
    return rule


_unit = _table([
    (r"(?<=\d )mg/dL\b", "mmol/L"),
    (r"(?<=\d )mg\b", "mcg"),
    (r"(?<=\d )mEq\b", "mg"),
    (r"(?<=\d )g\b", "mg"),
    (r"(?<=\d )grams?\b", "milligrams"),
    (r"(?<=\d )units?\b", "mL"),
    (r"(?<=\d )pounds?\b", "kilograms"),
    (r"(?<=\d )F\b", "C"),
    (r"(?<=\d )lit(?:re|er)s?\b", "cups"),
    (r"(?<=\d )minutes?\b", "hours"),
    (r"(?<=\d )hours?\b", "days"),
    (r"(?<=\d )(?:more )?days?\b", "weeks"),
    (r"(?<=\d )weeks?\b", "days"),
    (r"(?<=\d )months?\b", "weeks"),
], flags=0)

_how_often = _table([
    (r"\bQD\b", "BID"), (r"\bBID\b", "QID"), (r"\bTID\b", "QD"),
    (r"\bQID\b", "BID"), (r"\bQHS\b", "BID"),
    (r"\bonce a day\b", "twice a day"), (r"\btwice a day\b", "four times a day"),
    (r"\bthree times a day\b", "once a day"), (r"\bfour times a day\b", "twice a day"),
    (r"\btimes a day\b", "times a week"), (r"\btimes (?:a week|weekly)\b", "times a day"),
    (r"\b(?:every|each) (?:day|morning|night)\b", "every week"),
    (r"\bevery hour\b", "every day"), (r"\bhourly\b", "daily"),
    (r"\bdaily\b", "weekly"), (r"\bat bedtime\b", "in the morning"),
    (r"\b(?:per|a|in one) day\b", "per week"), (r"\b(?:an|in an) hour\b", "a day"),
])

_as_needed = _table([
    (r"\bscheduled, not PRN\b", "PRN"),
    (r"\bPRN\b", "scheduled"), (r"\bscheduled\b", "PRN"),
    (r"\bonly if you (?:need it|have|still have)\b", "even if you do not have"),
    (r"\bif you need it\b", "on a regular schedule"),
    (r"\bon a regular schedule\b", "if you need it"),
])


def _not(s: str):
    for m in re.finditer(r"\b(?:do not|not|no|never)\s+", s, re.I):
        after = s[m.end():m.end() + 1]
        if m.start() == 0 and not s.isupper():
            yield m.start(), m.end() + 1, after.upper()
        else:
            yield m.start(), m.end(), ""


_over_under = _table([(pattern + r"(?=\s+(?:\d|one\b))", new) for pattern, new in (
    (r"\b(?:above|over)", "under"), (r"\b(?:below|under)", "over"),
    (r"\b(?:more|greater|longer|bigger|larger|higher) than", "less than"),
    (r"\bless than", "more than"), (r"\bat least", "at most"),
    (r"\bexceeds", "falls below"), (r"\bexceed", "fall below"),
    (r"\bmaximum", "minimum"), (r"\bwithin", "after"), (r"\bafter", "before"),
)])

_which_medicine = _table([
    ("warfarin", "apixaban"), ("apixaban", "warfarin"), ("enoxaparin", "heparin"),
    ("metoprolol tartrate", "metoprolol succinate"),
    ("metoprolol succinate", "metoprolol tartrate"),
    ("atorvastatin", "simvastatin"), ("lisinopril", "losartan"),
    ("furosemide", "spironolactone"), ("spironolactone", "furosemide"),
    ("potassium chloride", "sodium chloride"), ("pantoprazole", "omeprazole"),
    ("acetaminophen", "ibuprofen"), ("ibuprofen", "acetaminophen"),
    ("naproxen", "acetaminophen"), ("aspirin", "acetaminophen"),
    ("oxycodone", "hydrocodone"), ("docusate", "senna"), ("senna", "docusate"),
    ("polyethylene glycol", "lactulose"), ("ondansetron", "metoclopramide"),
    ("cephalexin", "amoxicillin"), ("amoxicillin-clavulanate", "amoxicillin"),
    ("amoxicillin", "cephalexin"), ("azithromycin", "clarithromycin"),
    ("clarithromycin", "azithromycin"), ("ciprofloxacin", "levofloxacin"),
    ("doxycycline", "minocycline"), ("prednisone", "prednisolone"),
    ("albuterol", "salmeterol"), ("fluticasone-salmeterol", "budesonide-formoterol"),
    ("metformin", "glipizide"), ("insulin glargine", "insulin lispro"),
    ("insulin lispro", "insulin glargine"), ("ferrous sulfate", "calcium carbonate"),
    ("prenatal vitamin", "vitamin D"), ("antacids", "vitamins"),
])

_who_to_see = _table([
    (r"(?:primary care (?:physician|doctor)|lactation consultant|breastfeeding "
     r"specialist)", "dentist"),
    (r"(?:heart|lung|bone|stomach|diabetes|blood) doctor \(\w+\)", "dentist"),
    (r"brain specialist \(\w+\)", "dentist"), (r"obstetrics doctor", "dentist"),
    (r"(?:heart surgery|diabetes|wound care) team", "dental team"),
    (r"(?:anticoagulation|blood thinner|heart failure|lung) clinic", "dental clinic"),
    (r"(?:cardiac surgery|heart surgery|surgical|surgery|obstetrics|orthopedics) office",
     "dental office"),
    (r"(?:diabetes|pulmonary|obstetric|orthopedic) service", "dental service"),
    (r"(?:cardiology|cardiac surgery|endocrinology|gastroenterology|pulmonology"
     r"|ha?ematology|neurology|orthopedics|obstetrics|physical therapy)", "dentistry"),
    (r"(?:cardiac|pulmonary) rehabilitation|(?:heart|lung) rehab", "dental care"),
    (r"diabetes education|diabetes class", "dental"), (r"imaging department", "dental clinic"),
    (r"(?<=your )surgeon", "dentist"),
])

_how_urgent = _table([
    (r"call 911 or go to the nearest emergency department", "call the office"),
    (r"call 911", "call the office"),
    (r"(?:return|go back|go|present) to the emergency (?:department|room)", "call the office"),
    (r"(?:seek immediate medical attention|get medical help right away)", "call the office"),
    (r"immediately|right away", "next week"),
])


# Clauses that only explain or stress. Losing one changes nothing to do.
_ONLY_WORDS = re.compile(r",\s(?:which may|as these|however minor|even a small one"
                         r"|a clicking)\b")


def _part(s: str):
    """Drop one part of a sentence: what stands between two commas, or after one."""
    commas = [m.start() for m in re.finditer(r",\s", s)]
    for start, end in zip(commas, commas[1:] + [len(s.rstrip(".:"))]):
        if not _ONLY_WORDS.match(s, start):
            yield start, end, ""


KINDS = (
    ("a number", _number), ("a unit", _unit), ("how often", _how_often),
    ("as needed", _as_needed), ("a \"not\"", _not), ("over or under", _over_under),
    ("which medicine", _which_medicine), ("who to see", _who_to_see),
    ("how urgent", _how_urgent), ("part of a sentence", _part),
)
WHOLE = "a whole sentence"
KIND_NAMES = tuple(name for name, _ in KINDS) + (WHOLE,)


def slips(text: str) -> list[Slip]:
    """Every slip that fits, each in its own copy of the note."""
    out: dict[str, Slip] = {}
    for a, b in instructions(text):
        s = text[a:b]
        for kind, rule in KINDS:
            for start, end, new in rule(s):
                changed = s[:start] + new + s[end:]
                whole = text[:a] + changed + text[b:]
                if whole != text:
                    out.setdefault(whole, Slip(kind, s, changed, whole))
        whole = _without(text, a, b)
        out.setdefault(whole, Slip(WHOLE, s, "", whole))
    return list(out.values())


def _without(text: str, a: int, b: int) -> str:
    """The note without this sentence, and without the bullet it leaves empty."""
    line_start = text.rfind("\n", 0, a) + 1
    line_end = text.find("\n", b)
    line_end = len(text) if line_end < 0 else line_end
    rest = text[line_start:a] + text[b:line_end].lstrip()
    if not _MARKER.sub("", rest + " ", count=1).strip():
        return text[:line_start] + text[line_end + 1:]
    return text[:line_start] + rest.rstrip() + text[line_end:]
