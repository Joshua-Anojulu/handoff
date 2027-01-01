"""Deterministic extraction of clinical facts from discharge prose.

Why deterministic and not a model call: this extractor runs on the original
note and on the rewrite, and the diff between the two results is the project's
measurement. If the extractor were a language model, a language model would be
grading a language model, the measurement would inherit the grader's failures,
and nobody could reproduce the number. Regex and a vocabulary are worse at
language and far better at being an instrument. The model's job here is the
rewrite, which is the part that needs language.

One code path. There is no flag anywhere in this module that says whether the
text being read is an original or a simplification, because the moment such a
flag exists the comparison stops meaning anything.

The extractor's own accuracy is therefore a thing that has to be measured
rather than assumed, which is what `data/gold/` and `eval.py` are for.
"""
from __future__ import annotations

import re
from dataclasses import replace
from functools import lru_cache

from .amounts import AT_BEDTIME, ONCE_A_DAY, ONE_WEEKDAY, WITH_EACH_MEAL
from .lines import ON_HOLD, parts_of, read_lines
from .schema import FactSet, FollowUp, Medication, RedFlag, Restriction
from .shorthand import written_out
from .vocab import (ACTION_SEVERITY, ACTIONS, ACTIVITIES, BRAND_TO_GENERIC,
                    DRUGS, FOLLOWUP_ROLES, ROLE_SUBSUMES, SYMPTOM_SUBSUMES, SYMPTOMS,
                    alias_pattern, matching_keys)

# Many functions here are cached. They depend on nothing but one sentence, and
# the same sentences come back in every version of a note.

# ---------------------------------------------------------------------------
# numbers

NUMBER_WORDS = {
    "a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
    "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "eleven": 11,
    "twelve": 12, "fourteen": 14, "twenty": 20, "thirty": 30, "sixty": 60,
    "ninety": 90, "half": 0.5, "a half": 0.5, "one half": 0.5,
}
_NUM_WORD_RE = "|".join(sorted(NUMBER_WORDS, key=len, reverse=True))
NUM = rf"(?:\d{{1,3}}(?:,\d{{3}})+(?:\.\d+)?|\d+(?:\.\d+)?|{_NUM_WORD_RE})"       # 5, 0.4, 50,000, half


def parse_number(token: str) -> float | None:
    token = token.strip().lower()
    if not token:
        return None
    try:
        return float(token.replace(",", ""))
    except ValueError:
        return NUMBER_WORDS.get(token)


def _int_or_none(value: float | None) -> int | None:
    return None if value is None else int(round(value))


# ---------------------------------------------------------------------------
# units
#
# Normalisations that collapse two spellings of one instruction. Each one makes
# the measured error rate lower, so each is a plain equivalence a pharmacist
# would accept, not a loosening to make the numbers look good.

UNIT_ALIASES = [
    (r"milligrams?|\bmgs?\b", "mg", 1.0),
    (r"micrograms?|\bmcgs?\b|µg", "mcg", 1.0),
    (r"\bgrams?\b|\bgm\b|\bg\b", "g", 1.0),
    (r"\bmeqs?\b|milliequivalents?", "mEq", 1.0),
    (r"milliliters?|millilitres?|\bmls?\b|\bcc\b", "mL", 1.0),
    (r"tablespoons?|\btbsp\b", "mL", 15.0),
    (r"teaspoons?|\btsp\b", "mL", 5.0),
    (r"\b(?:international\s+)?units?\b|\bi\.?u\b", "unit", 1.0),
    (r"tablets?|pills?|capsules?|caplets?|\btabs?\b|\bcaps?\b", "tablet", 1.0),
    (r"puffs?|inhalations?", "puff", 1.0),
    (r"drops?|\bgtts?\b", "drop", 1.0),
    (r"patch(?:es)?", "patch", 1.0),
    (r"sprays?", "spray", 1.0),
    (r"suppositor(?:y|ies)", "suppository", 1.0),
    (r"percent|%", "%", 1.0),
]
UNIT_RE = "|".join(pattern for pattern, _, _ in UNIT_ALIASES)


def normalise_unit(raw: str) -> tuple[str, float]:
    """Return (canonical unit, multiplier to apply to the dose)."""
    text = raw.strip().lower()
    for pattern, canonical, factor in UNIT_ALIASES:
        if re.fullmatch(pattern, text, re.I):
            return canonical, factor
    return text, 1.0


# ---------------------------------------------------------------------------
# frequency
#
# "every 6 hours" and "four times a day" are kept distinct on purpose. They are
# not the same instruction: one means setting an alarm for 2am and the other
# means meals and bedtime. A rewrite that swaps them is flagged, and that is
# the intended behaviour rather than an extractor limitation.

_FREQ_RULES: list[tuple[str, object]] = [
    (rf"\bevery\s+({NUM})\s*(?:to|-|–)\s*({NUM})\s*h(?:ours?|rs?)?\b",
     lambda m: f"every {_fmt(m.group(1))} to {_fmt(m.group(2))} hours"),
    (rf"\bq\.?\s*({NUM})\s*(?:to|-|–)\s*({NUM})\s*h\b",
     lambda m: f"every {_fmt(m.group(1))} to {_fmt(m.group(2))} hours"),
    (rf"\bevery\s+({NUM})\s*h(?:ours?|rs?)?\b",
     lambda m: f"every {_fmt(m.group(1))} hours"),
    (rf"\bq\.?\s*({NUM})\s*h\b", lambda m: f"every {_fmt(m.group(1))} hours"),
    (r"\bevery\s+other\s+day\b|\bq\.?o\.?d\.?\b", "every other day"),
    (r"\b(?:four|4)\s*(?:x|times?)\s*(?:(?:a|per|each)?\s*day|daily)\b|\bq\.?i\.?d\.?\b", "four times daily"),
    (r"\b(?:three|3)\s*(?:x|times?)\s*(?:(?:a|per|each)?\s*day|daily)\b|\bt\.?i\.?d\.?\b", "three times daily"),
    (r"\b(five|5|six|6)\s*(?:x|times?)\s*(?:(?:a|per|each)?\s*day|daily)\b", lambda m: f"{_fmt(m.group(1))} times daily"),
    (WITH_EACH_MEAL, "three times daily"),
    (r"\btwice\s+(?:a|per|each)\s+day\b|\btwice\s+daily\b"
     r"|\b(?:two|2)\s*(?:x|times?)\s*(?:(?:a|per|each)?\s*day|daily)\b|\bb\.?i\.?d\.?\b"
     r"|\b(?:in\s+the\s+)?morning\s+and\s+(?:in\s+the\s+|at\s+)?(?:night|evening|bedtime)\b", "twice daily"),
    (r"\bonce\s+(?:a|per|each)\s+day\b|\bonce\s+daily\b|\bone\s+time\s+(?:a|per|each)\s+day\b"
     r"|\bevery\s+day\b|\bq\.?d\.?\b|\bdaily\b|\b(?:each|every)\s+(?:morning|evening)\b"
     rf"|{ONCE_A_DAY}", "once daily"),
    (rf"{AT_BEDTIME}|\bq\.?h\.?s\.?\b|\bnightly\b|\bevery\s+night\b", "at bedtime"),
    (rf"\b(twice)\s+(?:(?:a|per|each)\s+week|weekly)\b|\b({NUM})\s+times\s+(?:a|per|each)\s+week\b",
     lambda m: f"{'2' if m.group(1) else _fmt(m.group(2))} times weekly"),
    (r"\bonce\s+(?:a|per|each)\s+week\b|\bweekly\b|\bevery\s+week\b"
     rf"|{ONE_WEEKDAY}", "weekly"),
    (rf"\bevery\s+({NUM})\s+days?\b", lambda m: f"every {_fmt(m.group(1))} days"),
    (rf"\bevery\s+({NUM})\s+weeks?\b", lambda m: f"every {_fmt(m.group(1))} weeks"),
]

# Not "scheduled, not PRN", which says the opposite.
_AS_NEEDED = (r"(?<!\bnot\s)(?:\bas\s+needed\b|\bif\s+needed\b|\bwhen\s+needed\b|\bp\.?r\.?n\.?\b"
              r"|\b(?:if|when)\s+you\s+need\s+(?:it|them)\b|\bonly\s+if\b|\bas\s+required\b)")
_SYMPTOM = (r"(?:(?:you|your\s+child|he|she)\s+)?(?:wheezes?|coughs?|hurts?|itch(?:es)?"
            r"|feels?\s+(?:sick|pain|anxious|dizzy|nauseous)"
            r"|(?:have|has|gets?)\s+(?:an?\s+)?(?:pain|headache|trouble|fever|nausea|cramps?|itching)"
            r"|(?:are|is)\s+(?:short\s+of\s+breath|in\s+pain|anxious|wheezing|constipated))"
            r"|(?:the\s+)?(?:pain|panic|it)\s+(?:is|hits|hurts|starts)")
_PRN_RE = re.compile(
    _AS_NEEDED + rf"|\b(?:only\s+)?when\s+(?:{_SYMPTOM})\b"
    # "You may take it, every 8 hours at most" leaves it to the person.
    r"|\b(?:you|your\s+child|he|she)\s+(?:may|can)\s+(?:take|have|use|get)\b"
    # "Take 17 g once a day if you are constipated" is "as needed" too, but
    # "even if you are not eating" is the opposite.
    r"|(?<!\beven\s)\bif\s+(?:you|he|she|it|your\s+(?:child|baby|son|daughter)(?:'s\s+\w+)?"
    r"|your\s+(?:fever|temperature|pain|headache|cough|stomach))\s+(?:still\s+)?"
    r"(?:are|is|have|has|feels?|gets?|hurts?|cannot|can'?t)\b", re.I)


def _fmt(token: str) -> str:
    value = parse_number(token)
    if value is None:
        return token
    return str(int(value)) if float(value).is_integer() else str(value)


@lru_cache(maxsize=8192)
def normalise_frequency(text: str) -> str:
    """Canonical frequency string, with ' as needed' appended when PRN."""
    found = ""
    position = len(text) + 1
    for pattern, result in _FREQ_RULES:
        match = re.search(pattern, text, re.I)
        if match and match.start() < position:
            position = match.start()
            found = result(match) if callable(result) else result
    if found == "once daily" and re.search(rf"{AT_BEDTIME}|\bq\.?h\.?s\b|\bnightly\b|\bevery\s+night\b", text, re.I):
        found = "at bedtime"                    # "every evening before you go to sleep", "once a day at bedtime"
    if _PRN_RE.search(text):
        found = f"{found} as needed".strip() if found else "as needed"
    return found


# ---------------------------------------------------------------------------
# duration

_PERIOD_DAYS = {"day": 1, "week": 7, "month": 30, "year": 365, "hour": 0}

_UNTIL_FINISHED = re.compile(
    r"until\s+(?:it\s+is\s+|they\s+are\s+|the\s+\w+\s+is\s+)?(?:finished|gone|empty|done|used\s+up)"
    r"|finish\s+(?:the|all|every)\b|complete\s+the\s+(?:whole|entire|full)?\s*course"
    r"|take\s+all\s+of\s+(?:it|them)|until\s+you\s+finish", re.I)

_UNTIL_EVENT_RULES: list[tuple[str, str]] = [
    # Each rule maps many phrasings onto one canonical note, so that the
    # original's "until the staples are out" and the rewrite's "until your
    # staples come out" are the same instruction rather than a corruption.
    (r"until\s+(?:your\s+|the\s+)?(?:stitches|staples|sutures)\s+"
     r"(?:are\s+|have\s+|come\s+|been\s+)*(?:out|removed|taken\s+out)", "until staples out"),
    (r"until\s+(?:your\s+|the\s+)?(?:follow[\s-]?up|next\s+visit|next\s+appointment"
     r"|appointment|clinic\s+visit|recheck)|until\s+(?:you\s+are\s+)?(?:seen|rechecked)\b"
     r"|until\s+(?:your\s+|the\s+)?(?:[\w-]+\s+){1,3}(?:checks?|sees?|has\s+seen)\s+you\b", "until follow-up"),
    (r"until\s+(?:(?:your|a|the)\s+)?(?:[\w-]+\s+)?(?:surgeon|doctor|provider|clinician|nurse|specialist)\s+"
     r"(?:says|tells\s+you|clears\s+you|gives\s+the\s+ok|says\s+it\s+is\s+ok|has\s+(?:said|cleared|told\s+you))"
     r"|until\s+(?:you\s+are\s+)?cleared", "until cleared"),
    (r"until\s+(?:the\s+|your\s+)?(?:incisions?|wounds?|cuts?|it|they)\s+"
     r"(?:(?:is|are|has|have|fully|completely)\s+)*(?:healed|closed)", "until healed"),
]


_THEN_RE = re.compile(r",?\s*(?:and\s+)?(?:then\b|after\s+that\b,?)(?P<rest>[^.;]*)", re.I)
# The second half of a plan in a sentence of its own: "Then stop."
_CARRIES_ON = re.compile(r"(?:and\s+)?(?:then|after\s+that)\b", re.I)
_THEN_STOP = re.compile(r"^\s*(?:stop|discontinue|nothing|no\s+more)\b", re.I)


@lru_cache(maxsize=8192)
def extract_second_phase(text: str) -> tuple[float | None, str, int | None, str]:
    """The "then ..." half of a phased regimen.

    "Apixaban 10 mg PO BID for 7 days, then 5 mg PO BID for at least 6 months"
    is two orders, and the second one is the plan. "Prednisone 40 mg QD for 5
    days, then stop" is also two, and the second is a hard stop that must not
    be silently dropped either.
    """
    match = _THEN_RE.search(text)
    if not match:
        return None, "", None, ""
    rest = match.group("rest")
    if _THEN_STOP.match(rest):
        return None, "", None, "stop"
    dose, _, _ = _dose(rest)
    frequency = normalise_frequency(rest)
    days, note = _numeric_duration(rest)
    if dose is None and not frequency and days is None and not note:
        return None, "", None, ""
    return dose, frequency, days, note


@lru_cache(maxsize=8192)
def extract_duration(text: str) -> tuple[int | None, str]:
    """Return (days, note). Exactly one of the two is set when a duration is found."""
    if _UNTIL_FINISHED.search(text):
        return None, "until finished"
    for pattern, note in _UNTIL_EVENT_RULES:
        if re.search(pattern, text, re.I):
            return None, note
    # Only the first phase: anything after "then" belongs to the second one, so
    # "for 7 days, then 5 mg for 6 months" must not read as a 180-day course.
    head = _THEN_RE.split(text)[0]
    return _numeric_duration(head)


def _numeric_duration(text: str) -> tuple[int | None, str]:
    if _UNTIL_FINISHED.search(text):
        return None, "until finished"
    for pattern, note in _UNTIL_EVENT_RULES:
        if re.search(pattern, text, re.I):
            return None, note
    pattern = (rf"(?:for|over|x|during)\s+(?:at\s+least\s+|about\s+)?"
               rf"(?:the\s+(?:next|first)\s+)?({NUM})"
               rf"\s*(?:to|-|–)?\s*(?:{NUM})?\s*(day|week|month|year|hour)s?")
    match = re.search(pattern, text, re.I)
    if not match:
        match = re.search(rf"\b({NUM})\s+more\s+(day|week|month)s?\b|\b({NUM})[\s-]+(day|week|month)\s+course\b", text, re.I)
    if not match:
        return None, ""
    count, period = (group for group in match.groups() if group)
    count, period = parse_number(count), period.lower()
    if count is None:
        return None, ""
    if period == "hour":
        # "scheduled for 72 hours, then PRN" is a three-day course.
        return _int_or_none(count / 24) or None, ""
    return _int_or_none(count * _PERIOD_DAYS[period]), ""


_WITHIN_RE = re.compile(
    rf"(?:in|within|after|at)\s+(?:about\s+|around\s+|roughly\s+)?({NUM})"
    rf"\s*(?:to|-|–)\s*(?:{NUM})\s*(day|week|month)s?"
    rf"|(?:in|within|after|at)\s+(?:about\s+|around\s+|roughly\s+)?({NUM})\s*(day|week|month)s?",
    re.I)


@lru_cache(maxsize=8192)
def extract_window(text: str) -> int | None:
    """Days until an appointment. A range takes its lower bound: the earlier
    date is the one that constrains the person."""
    match = _WITHIN_RE.search(text)
    if not match:
        if re.search(r"\b(?:tomorrow|next\s+day)\b", text, re.I):
            return 1
        if re.search(r"\bnext\s+week\b", text, re.I):
            return 7
        return None
    count = parse_number(match.group(1) or match.group(3) or "")
    period = (match.group(2) or match.group(4) or "day").lower()
    if count is None:
        return None
    return _int_or_none(count * _PERIOD_DAYS[period])


# ---------------------------------------------------------------------------
# segmentation and negation

_BULLET = re.compile(r"^\s*(?:[-*•·]|\d+[.)])\s+")


# A full stop, or a semicolon in front of another order: "keep it dry; shower after 2 days".
_NEW_SENTENCE = re.compile(r"(?<=[.!?])\s+(?=[A-Z(])"
                           r"|(?<=;)\s+(?=(?:(?i:call|return|go|come|stop|avoid|do|hold|no|see|take|may|you|cover|keep|shower|bring))\b)")


def _pieces(line: str) -> list[str]:
    """The sentences of a line. A heading stays whole."""
    line = _BULLET.sub("", line).strip()
    found = [line] if line.endswith(":") else re.split(_NEW_SENTENCE, line)
    return [piece.strip() for piece in found if piece.strip()]


@lru_cache(maxsize=256)
def segments_with_lines(text: str) -> tuple[tuple[int, str], ...]:
    """Split into the units that carry one instruction each, keeping the line.

    Lines first, because discharge notes are bulleted, then sentences within a
    line. A line ending in a colon is kept as its own segment so the action it
    announces can be carried on to the bullets beneath it.

    The line number matters for one thing: a drug's daily ceiling is written in
    its own sentence but always on the drug's own line ("- Acetaminophen 1000 mg
    q8h PRN. Do not exceed 3000 mg per day."), so the carry can be restricted to
    the line rather than reaching back to whatever drug came last.
    """
    return tuple((index, piece) for index, line in enumerate(text.splitlines()) for piece in _pieces(line))


@lru_cache(maxsize=256)
def without_shorthand(text: str) -> tuple[str, dict[str, str]]:
    """The text with its shorthand written out, and how each sentence of that stood there before."""
    out, before = [], {}
    for line in text.splitlines():
        old = [] if line.lstrip().startswith("#") else _pieces(line)
        new = [written_out(piece) for piece in old]
        start = (_BULLET.match(line) or re.match(r"\s*", line)).end()
        written = line[:start] + " ".join(new)
        if new != old and _pieces(written) == new:
            line = written
            for now, was in zip(new, old):
                parts, halves = parts_of(now), parts_of(was)
                before.update(zip(parts, halves) if len(parts) == len(halves) else ((part, was) for part in parts))
                before[now] = was
        out.append(line)
    return "\n".join(out), before


def segments(text: str) -> list[str]:
    return [segment for _, segment in segments_with_lines(text)]


_NEGATION = re.compile(
    r"\b(?:do\s+not|don'?t|never|avoid|refrain\s+from|abstain|stay\s+away"
    r"|stop\s+(?:taking|using)|hold\s+(?:your|the|all)|no\s+longer\s+take|except(?!\s+(?:for\s+|on\s+)?\d|\s+on\b)"
    rf"|{ON_HOLD}"
    r"|should\s+not|must\s+not|cannot|can'?t|hold\s+off"
    # "Wait 2 weeks before driving" is a restriction and the words between
    # "wait" and "before" are the duration, so the pattern has to span them.
    r"|wait\b[^.;]{0,30}?\bbefore\b|wait\s+(?:to|until)"
    r"|skip|not\s+at\s+all|nothing\s+by|nothing\s+to\s+eat"
    r"|(?:stay|steer|keep)\s+(?:well\s+)?(?:clear|out)\s+of|give\s+up"
    r"|no\s+one|nobody|keep\s+(?:[^.;]{1,40}?\s+)?(?:away\s+from|off)|leave\s+[^.;]{1,30}?\s+alone)\b", re.I)
_BARE_NO = re.compile(r"(?:^|[:;,]\s*|\bwith\s+|\bso\s+)no\s+(?!longer)", re.I)
# "If you cannot sleep, take one" forbids nothing, and neither does "do not stop taking it".
_NO_BAN = re.compile(r"\b(?:if|when)\s+(?:you|he|she|your\s+(?:child|baby|son|daughter))\s+"
                     r"(?:cannot|can'?t|do(?:es)?\s+not|do(?:es)?n'?t|are\s+not|aren'?t|is\s+not|isn'?t)\b[^,;.]*"
                     r"|\b(?:do\s+not|don'?t|never)\s+(?:[a-z]+ly\s+)?"
                     r"(?:stop|skip|miss|omit|withhold|hold|leave\s+out|discontinue|quit|forget)\b", re.I)
_LIMIT = re.compile(r"\b(?:limit|restrict|keep\s+(?:it\s+)?(?:to|under|below)"
                    r"|not?\s+more\s+than|no\s+(?:heavier|greater)\s+than|up\s+to)\b", re.I)


@lru_cache(maxsize=8192)
def is_negated(segment: str) -> bool:
    segment = _NO_BAN.sub(" ", segment)
    return bool(_NEGATION.search(segment) or _BARE_NO.search(segment))


# ---------------------------------------------------------------------------
# medications

_DRUG_ALTERNATION = "|".join(
    re.escape(name) for name in
    sorted(set(DRUGS) | set(BRAND_TO_GENERIC), key=len, reverse=True))


def _drugs(also: tuple[str, ...] = ()) -> str:
    """Every medicine on the lists, and `also` these, which `names.py` found."""
    return "|".join([*map(re.escape, sorted(also, key=len, reverse=True)), _DRUG_ALTERNATION])


@lru_cache(maxsize=512)
def _drug_re(also: tuple[str, ...] = ()) -> re.Pattern:
    return re.compile(rf"\b({_drugs(also)})\b", re.I)


_INTO = r"\b(?:in|into|to)\s+(?:(?:the|your|each|both|either|left|right|affected|other)\s+){1,3}"
_ROUTES = {
    "oral": (r"(?<!nothing )\bby\s+mouth\b", r"\borally\b", r"(?<!n\.)\bp\.?o\.?\b", r"\bswallow"),
    "sublingual": (r"\bunder\s+(?:the|your)\s+tongue\b", r"\bsublingual",
                   r"\bs\.?l\.?\b"),
    "topical": (r"\btopical", r"\bon\s+(?:the|your)\s+skin\b", r"\brub\s+(?:it|this)\s+on\b",
                r"\bapply\s+(?:a\s+)?(?:thin\s+)?(?:layer|amount)\b"),
    "subcutaneous": (r"\bsubcutaneous", r"\bsub[\s-]?q\b", r"\bunder\s+the\s+skin\b",
                     r"\binject"),
    "intravenous": (r"\bintravenous", r"\bi\.?v\.?\b", r"\bthrough\s+(?:the|your)\s+iv\b",
                    r"\binto\s+(?:a|your)\s+vein\b"),
    "ophthalmic": (rf"{_INTO}eyes?\b", r"\bophthalmic", r"\beye\s+drops?\b"),
    "otic": (rf"{_INTO}ears?\b", r"\botic\b", r"\bear\s+drops?\b"),
    "inhaled": (r"\binhal", r"\bpuffs?\b", r"\bwith\s+(?:your|the)\s+inhaler\b"),
    "nasal": (rf"{_INTO}nostrils?\b", r"\bnasal", r"\bnose\s+spray\b"),
    "rectal": (r"\brectal", r"\bp\.?r\b(?!\.?n)", r"\bsuppositor", r"\bin\s+(?:the|your)\s+rectum\b"),
}


@lru_cache(maxsize=8192)
def _route(text: str) -> str:
    for canonical, patterns in _ROUTES.items():
        for pattern in patterns:
            if re.search(pattern, text, re.I):
                return canonical
    return ""


_DOSE_RE = re.compile(
    rf"({NUM})\s*(?:to|-|–|or)\s*({NUM})\s*({UNIT_RE})"
    rf"|({NUM})\s*({UNIT_RE})", re.I)


# "1 tablet (500 mg)" is 500 mg. With two tablets nobody knows whether each has that or both together.
_ONE = re.compile(rf"\b(?:1|one|an?)\s+(?:tablet|capsule|pill|caplet|tab|cap)\s*\(\s*({NUM}\s*(?:{UNIT_RE}))\s*\)", re.I)


# "From 300 mg to 600 mg", "up from 300 mg", "instead of 300 mg": that one is over.
_OLD = re.compile(rf"\b(?:from\s+{NUM}\s*(?:{UNIT_RE})\s*(?:to\b|,)"
                  rf"|(?:(?:up|down|changed?|increased?|decreased?|raised?|lowered?|reduced?)\s+from|instead\s+of)"
                  rf"\s+{NUM}\s*(?:{UNIT_RE}))", re.I)
# "Half of a 60 mg extended-release tablet."
_HALF = re.compile(r"\bhalf\s+(?=[^.;,()]{1,60}?\s(tablet|pill|capsule|patch)\b)", re.I)


def plain_amounts(text: str, also: tuple[str, ...] = ()) -> str:
    """Every number right in front of its unit: "1 warfarin tablet" becomes "1 tablet", and "1 tablet (500 mg)" 500 mg."""
    between = (rf"\b((?:{NUM}\s*(?:to|-|\u2013|or)\s*)?{NUM})\s+(?:[a-z]+-[a-z]+\s+)?(?:{_drugs(also)})\s+"
               rf"(?:(?:DS|XR|ER|SR|XL|CR|EC|[a-z]+-release|chewable|coated)\s+)*(?=(?:{UNIT_RE})(?![a-z]))")
    text = _between(between).sub(r"\1 ", text)
    counted = rf"\b(take|give|swallow|chew)\s+(one|two|three|four|[1-4])\s+(?=(?:{_drugs(also)})\b(?!\s*(?:\d|{UNIT_RE})))"
    text = _between(counted).sub(r"\1 \2 tablet ", text)             # "take one prenatal vitamin"
    return _ONE.sub(r"\1", _HALF.sub(r"half \1 ", text))


@lru_cache(maxsize=512)
def _between(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


_STRENGTHS = re.compile(r"(?<![\d/.])\d+(?:\.\d+)?/\d+(?:\.\d+)?\s*(?:mcg|mg)\b", re.I)      # "250/50 mcg" is how strong it is


@lru_cache(maxsize=8192)
def _dose(text: str) -> tuple[float | None, float | None, str]:
    found = list(_DOSE_RE.finditer(_STRENGTHS.sub(" ", text)))
    # "Timolol 0.5% 1 drop": how strong it is comes before how much of it.
    for match in sorted(found, key=lambda m: normalise_unit(m.group(3) or m.group(5))[0] == "%"):
        if match.group(3):
            low, high, raw = match.group(1), match.group(2), match.group(3)
        else:
            low, high, raw = match.group(4), None, match.group(5)
        unit, factor = normalise_unit(raw)
        value = parse_number(low)
        if value is None:
            continue
        top = parse_number(high) if high else None
        return (round(value * factor, 4),
                round(top * factor, 4) if top is not None else None,
                unit)
    return None, None, ""


_IN_MG = {"g": 1000, "mcg": 0.001}


def in_mg(dose: float | None, most: float | None, unit: str) -> tuple:
    """"1 g" and "1,000 mg" are one dose."""
    by = _IN_MG.get(unit, 1)
    return (dose and round(dose * by, 6), most and round(most * by, 6), "mg" if unit in _IN_MG else unit)


_AT_MOST = re.compile(rf"\b(?:max(?:imum)?(?:\s+of)?|at\s+most|(?:not?|never|do\s+not\s+take)\s+more\s+than|up\s+to"
                      rf"|do\s+not\s+exceed|limit(?:\s+to)?)\s*{NUM}\s*(?:{UNIT_RE})", re.I)


def _all_doses(text: str) -> frozenset:
    """Each amount that says how much to take: "20 mg tabs, 2 tabs" has two. A limit is none of them."""
    text, out = _AT_MOST.sub(" ", _OLD.sub(" ", text)), set()
    for match in _DOSE_RE.finditer(text):
        out.add(in_mg(*_dose(match.group())))
    return frozenset(out)


def canonical_drug(name: str) -> str:
    key = name.strip().lower()
    return BRAND_TO_GENERIC.get(key, key)


_BRACKET = re.compile(r"\s*\(\s*")


@lru_cache(maxsize=8192)
def _drug_windows(segment: str, also: tuple[str, ...] = ()) -> tuple[tuple[str, str], ...]:
    """Each drug in the segment with the slice of text that belongs to it.

    A drug owns the text from the end of the previous drug to the start of the
    next, so "take 500 mg of acetaminophen" and "acetaminophen 500 mg" both
    find their dose.
    """
    matches = []
    for match in _drug_re(also).finditer(segment):
        # "Insulin lispro (your mealtime insulin)" names one drug, not two.
        if not any(earlier.group(1).lower().startswith(match.group(1).lower() + " ")
                   for earlier in matches):
            matches.append(match)
    out = []
    for index, match in enumerate(matches):
        first = last = index
        # "Lantus (insulin glargine): inject 18 units." If no list has one of
        # the two, both get the dose, because nobody knows if they are the same.
        while also and last + 1 < len(matches) and _BRACKET.fullmatch(segment, matches[last].end(), matches[last + 1].start()):
            last += 1
        while also and first and _BRACKET.fullmatch(segment, matches[first - 1].end(), matches[first].start()):
            first -= 1
        start = matches[first - 1].end() if first else 0
        end = matches[last + 1].start() if last + 1 < len(matches) else len(segment)
        out.append((canonical_drug(match.group(1)), segment[start:end]))
    return tuple(out)


_MED_CUE = re.compile(
    r"\btake\b|\btaking\b|\buse\b|\busing\b|\bapply\b|\binject\b|\bcontinue\b"
    r"|\bstart\b|\bresume\b|\bgiven\b|\bprescri|\bswallow\b|\bplace\b|\bspray\b"
    r"|\bchew\b|\binhale\b|\bkeep\s+taking\b|\bmedication"
    # The plain-language forms too, so that rewriting "medications" as
    # "medicines" or "as prescribed" as "exactly as written here" does not stop
    # the sentence reading as a medication instruction. Checked mechanically by
    # scripts/check_vocab.py.
    r"|\bmedicine|\bprescription\b|\bwritten\s+here\b|\bput\s+ice\b", re.I)

# "Take 5 mg", "On Mondays, take 5 mg", "You can do this every 8 hours", "Each shot is 40 mg".
_TAKES = re.compile(
    r"(?:(?:on|at|in|for|every|each|once|twice|with|after|before|if|when)\b.{1,80}?\s|.{1,80}?[,:]\s+|then\s+|now\s+)?"
    r"(?:you\s+(?:can\s+|may\s+|should\s+|must\s+|now\s+|need\s+to\s+)*)?"
    r"(?:take|inject|inhale|swallow|chew|use|put|apply|place|spray|wear|breathe\s+in|drink\s+(?:it|this)|do\s+(?:it|this)"
    r"|repeat\s+(?:it|this))\b"
    r"|(?:the|your|each|one)\s+(?:dose|shot|injection|tablet|pill|capsule|patch|puff|drop|one)\s+(?:is|has|contains|stays|remains)\b"
    r"|days?\s+\d+(?:\s*(?:-|to|through)\s*\d+)?\s*[:,]\s+(?:take|use|inject)\b", re.I)
# The second step of a plan that doesn't say "then": "For the next five days, take 20 mg."
_NEXT = re.compile(rf"for\s+the\s+(?:next|following)\s+{NUM}\s+(?:day|week|month)s?\b"
                   rf"|days?\s+[2-9]\s*(?:-|to|through)\s*\d+\s*[:,]", re.I)

# A ceiling on a PRN drug. "Do not exceed 6 tablets in 24 hours" is the
# instruction that stops someone taking a safe dose eight times, and it sits in
# its own sentence after the drug line, so it needs the carry below.
_MAX_PER_DAY = re.compile(      # a whole word, or Zithromax 250 mg sets a limit
    rf"\b(?:do\s+not\s+exceed|(?:do\s+not|don'?t|never)\s+(?:take|use|have)\s+more\s+than"
    rf"|(?:not?|never)\s+more\s+than|never\s+(?:above|over)|at\s+most|maximum\s+(?:of\s+)?"
    rf"|max\s+(?:of\s+)?|up\s+to\s+a\s+maximum\s+of|limit\s+(?:yourself\s+)?to)"
    rf"\s*({NUM})\s*({UNIT_RE})?"
    rf"(?:[^.;]{{0,30}}?(?:in\s+(?:a|one|24|twenty[\s-]four)\s*(?:hour|hours|hrs|day)"
    rf"|per\s+day|a\s+day|each\s+day|daily|in\s+one\s+day))", re.I)


@lru_cache(maxsize=8192)
def _max_per_day(segment: str) -> str:
    match = _MAX_PER_DAY.search(segment)
    if not match:
        return ""
    amount = parse_number(match.group(1))
    if amount is None:
        return ""
    unit = normalise_unit(match.group(2))[0] if match.group(2) else "doses"
    multiplier = normalise_unit(match.group(2))[1] if match.group(2) else 1.0
    total = amount * multiplier
    return f"{_fmt(str(total))} {unit}"


# Opposite instructions that otherwise look identical. The basal insulin in the
# DKA note must be taken even when the person is not eating; the bolus insulin
# must be skipped when the meal is.
_HOLD_RULES: list[tuple[str, str]] = [
    (r"even\s+if\s+(?:you\s+)?(?:are\s+|do\s+)?(?:not|don'?t|aren'?t)\s+eat",
     "take even if not eating"),
    (r"even\s+(?:if|when|once)\s+(?:(?:you\s+)?(?:feel(?:ing)?|are)\s+(?:better|well|fine)|symptoms\s+resolve)",
     "take even if feeling better"),
    (r"(?:omit|skip|hold)\s+(?:the\s+|this\s+|your\s+)?dose\s+if\s+you\s+skip"
     r"|(?:omit|skip|hold)\s+(?:(?:the\s+|this\s+|that\s+|your\s+)?dose\s+)?if\s+(?:you\s+are\s+)?not\s+eating"
     r"|if\s+you\s+(?:are\s+not\s+(?:eating|going\s+to\s+eat)|do(?:\s+not|n'?t)\s+eat),?\s+(?:skip|omit|hold|do\s+not\s+take)",
     "omit if the meal is skipped"),
    (r"if\s+you\s+(?:skip|miss)\s+(?:a|the|your|that)\s+meal,?\s+(?:skip|omit|do\s+not\s+take)",
     "omit if the meal is skipped"),
    (r"(?:omit|skip|hold)\s+(?:the\s+|this\s+|your\s+)?dose\s+if|leave\s+(?:the|this|that|your)\s+dose\s+out\s+if", "omit if"),
    (r"with\s+(?:(?:a|your|each|every|the|all|some|of|three|3)\s+)*(?:food|meals?|something\s+to\s+eat)\b", "take with food"),
    (r"(?:on\s+)?(?:an\s+)?empty\s+stomach|with\s+no\s+food", "take on an empty stomach"),
    (r"do\s+not\s+(?:double|take\s+two\s+doses)", "do not double a missed dose"),
]


# A rule about whether to take the dose at all outranks advice about what to
# take it with. "Insulin lispro ... with meals. Omit the dose if you skip the
# meal." contains both, and keeping the first one found recorded the bolus
# insulin as "take with food", losing the instruction that distinguishes it
# from the basal one.
_HOLD_RANK = {"omit if the meal is skipped": 3, "take even if not eating": 3,
              "omit if": 2, "take even if feeling better": 2,
              "do not double a missed dose": 2}


@lru_cache(maxsize=8192)
def _hold_rule(segment: str) -> str:
    best, rank = "", -1
    for pattern, label in _HOLD_RULES:
        if re.search(pattern, segment, re.I) and _HOLD_RANK.get(label, 1) > rank:
            best, rank = label, _HOLD_RANK.get(label, 1)
    return best


def _better_hold(existing: str, candidate: str) -> bool:
    return bool(candidate) and _HOLD_RANK.get(candidate, 1) > _HOLD_RANK.get(existing, 0)


def extract_medications(text: str, also: tuple[str, ...] = ()) -> list[Medication]:
    out: dict[str, Medication] = {}
    recent, recent_line = "", -1
    named, named_line = set(), -1
    about: dict[int, set[str]] = {}
    for line_no, segment in segments_with_lines(text):
        about.setdefault(line_no, set()).update(name for name, _ in _drug_windows(segment, also))
    for line_no, segment in segments_with_lines(text):
        ceiling, windows = _max_per_day(segment), _drug_windows(segment, also)
        # "Take 15 mg on Sunday and never take it daily" has an order in front of its "not".
        order = _NEGATION.split(segment)[0] if is_negated(segment) else segment
        # "Warfarin is your blood thinner. Take 5 mg once a day." Or the other way round. With two medicines on a line
        # it has to be the only one of the sentence before.
        one = about[line_no] if len(about[line_no]) == 1 else named if named_line == line_no else set()
        if windows:
            named, named_line = {name for name, _ in windows}, line_no
        if not windows and len(one) == 1 and _TAKES.match(order) and (order == segment or _all_doses(order)):
            (name,) = one
            further = name in out and (_CARRIES_ON.match(segment) or _NEXT.match(segment) and out[name].dose is not None)
            if not further and (_all_doses(segment) or normalise_frequency(segment) not in ("", "as needed")):
                windows = ((name, segment),)
        if not windows:
            # A sentence that names no medicine belongs to the one before it on
            # the same line. Not simply to the most recent one: with that looser
            # rule, deleting a medicine's sentence handed its ceiling to
            # whichever medicine happened to come before it.
            if recent in out and line_no == recent_line:
                out[recent] = _carry(out[recent], segment, ceiling)
            continue
        # A "not" makes it a restriction, unless the medicine stands outside of
        # it with a dose of its own: "you may take oxycodone 5 mg, never more
        # than 6 tablets in 24 hours".
        negated = is_negated(segment)
        has_cue = bool(_MED_CUE.search(segment))
        for name, window in windows:
            amounts = plain_amounts(window, also)
            dose, dose_max, unit = _dose(_OLD.sub(" ", _NEGATION.split(amounts)[0] if negated else amounts))
            if negated and (dose is None or _under_a_not(segment, name, also)):
                if ceiling and name in out and not out[name].max_per_day:
                    out[name] = replace(out[name], max_per_day=ceiling)
                continue
            if dose is None and any(other.startswith(name + " ") for other in out):
                # A bare "insulin" in a sentence about the insulin prescribed on
                # the line above is the same drug, not a third one. Creating a
                # fact for it invented a drug and stole the sentence's hold rule
                # from the drug it belonged to.
                rule = _hold_rule(window)
                if rule and recent.startswith(name + " ") and not out[recent].hold_rule:
                    out[recent] = replace(out[recent], hold_rule=rule)
                continue
            head = _THEN_RE.split(window)[0]
            frequency = normalise_frequency(head)
            days, note = extract_duration(window)
            then_dose, then_freq, then_days, then_note = extract_second_phase(window)
            if not (has_cue or dose is not None or frequency):
                continue                  # a bare drug mention is not an instruction
            candidate = Medication(
                name=name, dose=dose, dose_max=dose_max, unit=unit,
                route=_route(window), frequency=frequency,
                duration_days=days, duration_note=note,
                max_per_day=ceiling, then_dose=then_dose,
                then_frequency=then_freq, then_duration_days=then_days,
                then_duration_note=then_note, hold_rule=_hold_rule(window),
                amounts=_all_doses(plain_amounts(head, also)), span=segment.strip())
            existing = out.get(name)
            out[name] = candidate if existing is None else _merge_med(existing, candidate)
            recent, recent_line = name, line_no
    return list(out.values())


def _carry(med: Medication, segment: str, ceiling: str) -> Medication:
    """What a sentence of its own adds to the medicine before it."""
    if ceiling and not med.max_per_day:
        med = replace(med, max_per_day=ceiling)       # "Do not exceed 6 tablets a day."
    rule = _hold_rule(segment)
    if _better_hold(med.hold_rule, rule):
        med = replace(med, hold_rule=rule)            # "Omit the dose if you skip the meal."
    if _UNTIL_FINISHED.search(segment) and not med.duration_note:
        med = replace(med, duration_note="until finished")   # "Complete the full course."
    later = _CARRIES_ON.match(segment) or _NEXT.match(segment)
    if re.search(_AS_NEEDED, segment, re.I) and not later and not _action(segment):       # but not "call if needed"
        med = replace(med, frequency=_how_often(med.frequency, "as needed", segment))
    if later and not (med.then_dose or med.then_frequency or med.then_duration_note):
        dose, frequency, days, note = extract_second_phase(      # "Then stop."
            segment if _CARRIES_ON.match(segment) else f"then {segment}")
        med = replace(med, then_dose=dose, then_frequency=frequency,
                      then_duration_days=days, then_duration_note=note)
    return med


def _how_often(first: str, second: str, span: str) -> str:
    """Two sentences may share it: "If it hurts, take one. You can do this every 8 hours." Or the other way round, but
    then it has to be said outright, because "take it with food if you feel sick" is no "as needed"."""
    pace = second.removesuffix("as needed").strip()
    if pace and first == "as needed" or second == "as needed" and first and re.search(_AS_NEEDED, span, re.I):
        return f"{pace or first.removesuffix('as needed').strip()} as needed".strip()
    return first or second


def _under_a_not(segment: str, drug: str, also: tuple[str, ...]) -> bool:
    """Is this medicine what the sentence forbids?"""
    ban = _NEGATION.search(segment) or _BARE_NO.search(segment)
    return ban is None or drug in (name for name, _ in _drug_windows(segment[ban.start():], also))


def _merge_med(first: Medication, second: Medication) -> Medication:
    """One drug mentioned twice is one instruction. Fill blanks from the second
    mention rather than letting a later partial restatement overwrite a full one."""
    def pick(a, b):
        return a if a not in (None, "") else b
    was, now = (in_mg(med.dose, med.dose_max, med.unit) for med in (first, second))
    if was[0] and now[0] and was[2] == now[2] and was != now:    # "Take 10 mg on Sundays for 3 weeks" is another order
        return replace(first, amounts=first.amounts | second.amounts)
    return Medication(
        name=first.name,
        dose=pick(first.dose, second.dose),
        dose_max=pick(first.dose_max, second.dose_max),
        unit=pick(first.unit, second.unit),
        route=pick(first.route, second.route),
        frequency=_how_often(first.frequency, second.frequency, second.span),
        duration_days=pick(first.duration_days, second.duration_days),
        duration_note=pick(first.duration_note, second.duration_note),
        max_per_day=pick(first.max_per_day, second.max_per_day),
        then_dose=pick(first.then_dose, second.then_dose),
        then_frequency=pick(first.then_frequency, second.then_frequency),
        then_duration_days=pick(first.then_duration_days, second.then_duration_days),
        then_duration_note=pick(first.then_duration_note, second.then_duration_note),
        hold_rule=pick(first.hold_rule, second.hold_rule),
        amounts=first.amounts | second.amounts, span=first.span)


# ---------------------------------------------------------------------------
# follow-ups

_FOLLOWUP_CUE = re.compile(
    # "\bsee\b" rather than "see your": a simplifier that rewrites "follow up
    # with cardiology" as "see cardiology" has kept the appointment, and the
    # narrower cue scored that as a deleted appointment.
    r"\bfollow[\s-]?up\b|\bappointment\b|\bsee\b|\bvisit\b"
    # "schedule" as a verb only. The bare word matched "resume the normal
    # schedule" in a missed-dose instruction and invented an appointment.
    r"|\bto\s+schedule\b|\bschedule\s+(?:an?\s+|your\s+)?(?:appointment|visit|follow)"
    r"|\bcome\s+back\b|\breturn\s+to\s+(?:clinic|your|work)\b"
    r"|\bcheck[\s-]?up\b|\brecheck\b|\bbe\s+seen\b|\bgo\s+over\s+your\b"
    r"|\bget\s+an?\s+(?:\w+\s+)?test\b|\bstarts?\s+in\b|\bsigned\s+you\s+up\b"
    # An appointment the clinic makes rather than the patient: "the
    # anticoagulation clinic will check your INR in 3 days", "physical therapy
    # begins in 2 days", "the programme will contact you within 2 weeks".
    r"|\bwill\s+(?:check|see|call|contact|phone)\b|\bbegins?\s+in\b"
    r"|\bhas\s+been\s+(?:placed|ordered|arranged)\b"
    # Both wordings: the glossary rewrites "indicated" as "needed", and with
    # only the clinical form here a scheduled chest x-ray disappeared.
    r"|\bis\s+(?:required|indicated|needed|due|scheduled)\s+in\b", re.I)


_SAME_VISIT = re.compile(r"\bat\s+(?:that|this|the\s+same)\s+(?:visit|appointment|time)\b", re.I)


@lru_cache(maxsize=8192)
def _roles(segment: str) -> tuple[str, ...]:
    return tuple(_drop_covered(matching_keys(FOLLOWUP_ROLES, segment), ROLE_SUBSUMES))


def _drop_covered(found: list[str], covers: dict[str, tuple[str, ...]]) -> list[str]:
    """When a specific entry fires, the general one it contains does not."""
    covered = {general for name in found for general in covers.get(name, ())}
    return [name for name in found if name not in covered]


def extract_follow_ups(text: str) -> list[FollowUp]:
    seen: dict[tuple[str, int | None], tuple[str, str]] = {}
    last, last_line = None, -1
    for line_no, segment in segments_with_lines(text):
        if is_negated(segment) or segment.rstrip().endswith(":"):
            # A bare section header ("Follow-up:") announces appointments; it is
            # not one itself.
            continue
        if _action(segment) == "emergency":
            # "Return to the emergency department immediately if ..." is a
            # warning sign, not an appointment. Without this the extractor
            # invented an undated appointment from every such sentence.
            continue
        window = extract_window(segment)
        if window is None and line_no == last_line and _SAME_VISIT.search(segment):
            window = last
        last, last_line = window, line_no
        roles = _roles(segment)
        if len(segment.split()) <= 3 and window is None and not roles:
            # A standalone section heading, "FOLLOW-UP" on its own line with no
            # colon. It was producing an undated appointment with an unnamed
            # clinic in every note that uses that heading style.
            continue
        # "Contact your primary care physician within 1 week" and "you need
        # another chest x-ray in 6 weeks" name none of the cues. Somebody to see
        # plus a time to see them is enough, and both are required, so that
        # "call the office if you have a fever" stays a warning sign.
        if not (_FOLLOWUP_CUE.search(segment) or roles and window is not None):
            continue
        if not roles:
            # A named clinician with no role word lands in one generic bucket,
            # the same bucket the rewrite's "your doctor" lands in. Without this
            # a name-to-role simplification would score as a false error.
            roles = ("clinic",)
        for role, window in _windows(segment, roles, window):
            seen.setdefault((role, window),
                            (segment.strip(), _said(FOLLOWUP_ROLES, role, segment)))
    return assign_ordinals([(role, window, span, said)
                            for (role, window), (span, said) in seen.items()])


def _windows(segment: str, roles: tuple[str, ...], window: int | None) -> list[tuple[str, int | None]]:
    """"See your family doctor in one week and the heart doctor in two" has a date for each. Every one of them has to
    stand behind its name, or nobody knows whose it is."""
    starts = sorted((match.start(), role) for role in roles
                    if role in FOLLOWUP_ROLES and (match := alias_pattern(tuple(FOLLOWUP_ROLES[role])).search(segment)))
    ends = [start for start, _ in starts[1:]] + [len(segment)]
    own = {role: extract_window(segment[start:end]) for (start, role), end in zip(starts, ends)}
    return [(role, own[role]) for role in roles] if len(own) == len(roles) > 1 and all(own.values()) else [
        (role, window) for role in roles]


def _said(table: dict, key: str, segment: str) -> str:
    """The words in the text that matched this entry of a table."""
    match = alias_pattern(tuple(table[key])).search(segment) if key in table else None
    return match.group() if match else ""


def assign_ordinals(rows: list[tuple[str, int | None, str, str]]) -> list[FollowUp]:
    """Number repeated roles in window order, soonest first.

    Also drops a windowless duplicate of a role that has a dated appointment:
    "follow up with cardiology" and "follow up with cardiology in 7 days" are
    one appointment mentioned twice, not two.
    """
    dated = {row[0] for row in rows if row[1] is not None}
    kept = [row for row in rows if row[1] is not None or row[0] not in dated]
    out: list[FollowUp] = []
    for role in sorted({row[0] for row in kept}):
        group = sorted((row for row in kept if row[0] == role),
                       key=lambda row: (row[1] is None, row[1] or 0))
        for index, (_, window, span, said) in enumerate(group, start=1):
            out.append(FollowUp(who=role, within_days=window, ordinal=index,
                                span=span, said=said))
    return out


# ---------------------------------------------------------------------------
# red flags

_CEILING_WORDS = r"over|above|higher\s+than|more\s+than|greater\s+than|at\s+or\s+above|exceeds?|>=?"
_FLOOR_WORDS = r"below|under|less\s+than|lower\s+than|fewer\s+than|at\s+or\s+below|<=?"
_THRESHOLD_UNITS = (r"°\s*f|°\s*c|\bf\b|fahrenheit|\bc\b|celsius|degrees?"
                    r"|pounds?|lbs?|kilograms?|kgs?|mg/dl|mmol/l|mg\b"
                    r"|minutes?|mins?|hours?|pads?|times?|beats?|litres?|liters?")
_THRESHOLD_RE = re.compile(
    rf"(?P<dir>{_CEILING_WORDS}|{_FLOOR_WORDS})\s*"
    rf"(?P<num>{NUM})\s*(?P<unit>{_THRESHOLD_UNITS})?"
    # The denominator, when there is one. "Over 3 pounds" is not a warning
    # sign; "over 3 pounds in one day" is. Two notes weigh gain that way and
    # one counts pads an hour, and without this the value looked complete
    # while the part that made it a threshold was gone.
    rf"(?:\s*(?:in|per|an|a|each)\s+(?:an?\s+|one\s+|24\s+|twenty[\s-]four\s+)?"
    rf"(?P<per>day|hour|week|night|24\s*hours?))?", re.I)

_CEILING_RE = re.compile(_CEILING_WORDS, re.I)


def _threshold_text(match: re.Match) -> str:
    """Canonical threshold, keeping the comparison direction and the unit.

    "over 101 F" and "below 70 mg/dL" are a ceiling and a floor. Stored as the
    bare numbers 101 and 70 they were indistinguishable, so a rule about
    hypoglycaemia read as a rule about hyperglycaemia, and a rewrite could
    invert one without the diff noticing.
    """
    direction = "over" if _CEILING_RE.fullmatch(match.group("dir").strip()) else "below"
    unit = (match.group("unit") or "").strip().lower()
    unit = {"f": "F", "fahrenheit": "F", "°f": "F", "c": "C", "celsius": "C",
            "°c": "C", "lb": "pounds", "lbs": "pounds", "pound": "pounds",
            "kg": "kilograms", "kgs": "kilograms", "kilogram": "kilograms",
            "mg/dl": "mg/dL", "mmol/l": "mmol/L", "min": "minutes",
            "mins": "minutes", "minute": "minutes", "hour": "hours",
            "pad": "pads", "time": "times", "beat": "beats",
            "litre": "L", "litres": "L", "liter": "L", "liters": "L",
            "degree": "degrees"}.get(unit, unit)
    out = f"{direction} {_fmt(match.group('num'))}" + (f" {unit}" if unit else "")
    per = (match.groupdict().get("per") or "").strip().lower()
    if per:
        per = "day" if per.replace(" ", "").startswith("24hour") else per
        out += f" per {per}"
    return out


_URGENCY = re.compile(
    r"\bimmediately\b|\bright\s+away\b|\bat\s+once\b|\bstraight\s+away\b"
    r"|\bwithout\s+delay\b|\burgent", re.I)


_A_NAME = re.compile(r"\bcall(?:ed|s)?\s+(?:this|that|it)\b(?!\s+(?:number|phone|line|office|clinic))", re.I)


@lru_cache(maxsize=8192)
def _action(segment: str) -> str:
    found = matching_keys(ACTIONS, _A_NAME.sub(" ", segment))       # "We call that a clot" asks for no call
    if not found:
        return ""
    best = max(found, key=lambda a: ACTION_SEVERITY[a])
    if best == "call" and _URGENCY.search(segment):
        # "Call the obstetric service immediately" is not the same instruction
        # as "call the office". The urgency word can sit anywhere in the
        # sentence, so it is matched separately rather than as a fixed phrase.
        return "call urgently"
    return best


def _drop_subsumed(found: list[str]) -> list[str]:
    return _drop_covered(found, SYMPTOM_SUBSUMES)


@lru_cache(maxsize=8192)
def _symptom_positions(segment: str) -> tuple[tuple[int, str, str], ...]:
    """Where each symptom is mentioned and in which words, so a threshold can
    be tied to one.

    A warning list is often one sentence: "temperature above 101 F, intractable
    vomiting, worsening flank pain, hypotension, or decreased urine output".
    Attaching that sentence's single threshold to every symptom in it produced
    facts like "fainting, threshold 101", and then any edit anywhere in the
    sentence reported five corruptions instead of one.
    """
    out = []
    for name, aliases in SYMPTOMS.items():
        match = alias_pattern(tuple(aliases)).search(segment)
        if match:
            out.append((match.start(), name, match.group()))
    keep = set(_drop_subsumed([name for _, name, _ in out]))
    return tuple(sorted(item for item in out if item[1] in keep))


_CONDITIONAL = re.compile(
    r"\bif\b|\bwhen\b|\bany\s+of\s+(?:the\s+)?follow|\bfor\s+any\b"
    r"|\bshould\s+you\b|\bin\s+case\s+of\b|\bwatch\s+for\b"
    r"|\bsigns?\s+of\b|\bsymptoms?\s+of\b|\bdevelop\b|\bexperience\b"
    r"|\bnotice\b|\breport\s+any\b"
    # "Call the office for fever over 101" is the commonest form of all and has
    # no conditional word in it. An action verb followed by "for" is the
    # condition. The first version of this gate missed every note written that
    # way, which was five of fifteen.
    r"|\b(?:call|contact|phone|notify|return|present|come|go|seek)\b[^.;:]{0,40}?\bfor\b",
    re.I)


def carried_actions(parts: list[str]) -> list[tuple[str, str]]:
    """What each sentence tells a person to do about a warning sign, and what
    of that comes from the heading above it.

    In "Call the office right away for any of the following:" the action
    belongs to the bullets underneath, until the next heading of that kind.
    """
    out, carried = [], ""
    for segment in parts:
        action = _action(segment)
        if segment.rstrip().endswith(":"):
            carried = action
        out.append((action or carried, carried))
    return out


def extract_red_flags(text: str) -> list[RedFlag]:
    out: dict[str, RedFlag] = {}
    parts = segments(text)
    for segment, (effective, carried) in zip(parts, carried_actions(parts)):
        if not effective or not (carried or _CONDITIONAL.search(segment)):
            continue
        found = _symptom_positions(segment)
        thresholds = _attach_thresholds(segment, found)
        for _, symptom, said in found:
            existing = out.get(symptom)
            threshold = thresholds.get(symptom, "")
            if existing is None or ACTION_SEVERITY[effective] > ACTION_SEVERITY[existing.action]:
                out[symptom] = RedFlag(symptom=symptom, action=effective,
                                       threshold=threshold, span=segment.strip(),
                                       said=said)
            elif threshold and not existing.threshold:
                out[symptom] = replace(existing, threshold=threshold)
    return list(out.values())


def _attach_thresholds(segment: str, found: tuple[tuple[int, str, str], ...]) -> dict[str, str]:
    """Give each threshold to the symptom it follows, not to the whole sentence."""
    out: dict[str, str] = {}
    for match in _THRESHOLD_RE.finditer(segment):
        if parse_number(match.group("num")) is None:
            continue
        owners = [name for position, name, _ in found if position <= match.start()]
        if owners:
            out.setdefault(owners[-1], _threshold_text(match))
    return out


# ---------------------------------------------------------------------------
# restrictions

_WEIGHT_LIMIT = re.compile(
    rf"({NUM})\s*(pounds?|lbs?|kilograms?|kgs?)\b", re.I)


@lru_cache(maxsize=8192)
def _activities(segment: str) -> tuple[str, ...]:
    return tuple(matching_keys(ACTIVITIES, segment))


_WAIT_RE = re.compile(
    rf"\bwait\s+(?:(?:at\s+least|about|around)\s+)?({NUM})\s*(day|week|month)s?", re.I)

# The clause that outlives the stated number. "Do not drive for 5 days, and not
# at all while taking oxycodone" has two limits and the second is the binding
# one; four notes in the corpus are written this way.
_CONDITION_RULES: list[tuple[str, str]] = [
    (r"while\s+(?:you\s+are\s+)?(?:still\s+)?(?:(?:tak|us)\w*|on)\s+(?:the\s+|your\s+|any\s+|strong\s+)*"
     r"(DRUGS|(?:opioids?|narcotics?)(?:\s+pain\s+(?:medicines?|medications?|pills?))?|pain\s+(?:medicines?|medications?|pills?)"
     r"|sedating\s+medication)",
     "while taking {0}"),
    (r"\bunassisted\b|\bwithout\s+(?:any\s+)?help\b|\bon\s+your\s+own\b", "unassisted"),
    (r"\bunsupervised\b", "unsupervised"),
    (r"until\s+you\s+(?:are\s+symptom[\s-]free|have\s+no\s+(?:more\s+)?symptoms)",
     "until symptom free"),
    (r"\bat\s+all\b(?=[^.;]*while)", ""),
]


@lru_cache(maxsize=8192)
def _condition(segment: str, also: tuple[str, ...] = ()) -> str:
    for pattern, template in _CONDITION_RULES:
        match = re.search(pattern.replace("DRUGS", _drugs(also)), segment, re.I)
        if not match or not template:
            continue
        if match.groups():
            drug = canonical_drug(match.group(1))
            return template.format("pain medicine" if re.match(r"(?:opioid|narcotic|pain)", drug) else drug)
        return template
    return ""


def extract_restrictions(text: str, also: tuple[str, ...] = ()) -> list[Restriction]:
    out: dict[str, Restriction] = {}
    for segment in segments(text):
        negated = is_negated(segment)
        limited = bool(_LIMIT.search(segment))
        if not (negated or limited):
            continue
        days, note = extract_duration(segment)
        if days is None and not note:
            wait = _WAIT_RE.search(segment)
            if wait:
                count = parse_number(wait.group(1))
                if count is not None:
                    days = _int_or_none(count * _PERIOD_DAYS[wait.group(2).lower()])
        weight = _WEIGHT_LIMIT.search(segment)
        limit = ""
        if weight:
            unit = "pounds" if weight.group(2).lower().startswith(("p", "lb")) else "kilograms"
            limit = f"{_fmt(weight.group(1))} {unit}"

        names = list(_activities(segment))
        covered = {alias.rstrip("*") for key in names for alias in ACTIVITIES[key]}
        for drug, _ in _drug_windows(segment, also):
            # "Do not take ibuprofen" is already the `nsaids` restriction, so it
            # must not also become a separate "taking ibuprofen" one.
            if drug not in covered:
                names.append(f"taking {drug}")
        condition = _condition(segment, also)
        for name in names:
            # A "while taking <drug>" clause does not constrain the drug it
            # names; "do not drive while taking oxycodone" restricts driving.
            own_condition = "" if name == f"taking {condition[13:]}" else condition
            candidate = Restriction(activity=name, duration_days=days,
                                    duration_note=note,
                                    limit=limit if name == "lifting" else "",
                                    condition=own_condition,
                                    span=segment.strip(),
                                    said=_said(ACTIVITIES, name, segment))
            existing = out.get(name)
            if existing is None:
                out[name] = candidate
            else:
                out[name] = Restriction(
                    activity=name,
                    duration_days=existing.duration_days if existing.duration_days is not None else days,
                    duration_note=existing.duration_note or note,
                    limit=existing.limit or candidate.limit,
                    condition=existing.condition or own_condition,
                    span=existing.span, said=existing.said)
    return list(out.values())


# ---------------------------------------------------------------------------

def _sources(text: str, facts: FactSet) -> dict[str, set[tuple]]:
    """Which facts each sentence gave.

    Most facts name their own sentence. A daily ceiling or a hold rule is a
    sentence of its own that belongs to the medicine before it on the same
    line, and a heading like "Call 911 for:" belongs to every sign under it.
    """
    out: dict[str, set[tuple]] = {}
    for fact in facts.facts():
        out.setdefault(fact.span, set()).add(fact.key)
    medicines = {m.span: m.to_fact().key for m in facts.medications}
    signs = {}
    for flag in facts.red_flags:
        signs.setdefault(flag.span, set()).add(flag.to_fact().key)
    medicine, medicine_line, heading = None, -1, ""
    for line, segment in segments_with_lines(text):
        if segment in medicines:
            medicine, medicine_line = medicines[segment], line
        elif line == medicine_line and _belongs_to_medicine(segment):
            out.setdefault(segment, set()).add(medicine)
        if segment.endswith(":"):
            heading = segment if _action(segment) else ""
        elif heading and segment in signs:
            out.setdefault(heading, set()).update(signs[segment])
    return out


def stated_in(facts: FactSet, key: tuple, field: str, value: object) -> str:
    """The sentence that gives this value, when it is not the fact's own one:
    "Do not exceed 6 tablets", next to the medicine it is about."""
    read = {"daily ceiling": _max_per_day, "hold rule": _hold_rule}.get(field)
    return next((sentence for sentence, keys in facts.sources.items()
                 if read and value and key in keys and read(sentence) == value), "")


def _belongs_to_medicine(segment: str) -> bool:
    return bool(_max_per_day(segment) or _hold_rule(segment)
                or extract_duration(segment)[1] == "until finished"
                or _CARRIES_ON.match(segment) or _NEXT.match(segment))


def extract(text: str, also: tuple[str, ...] = ()) -> FactSet:
    """The one entry point. Called on the original and on every rewrite. `also`
    are medicines that no list has and that `names.py` found in the two texts."""
    given = text
    text, before = without_shorthand(text)
    facts = FactSet(
        medications=sorted(extract_medications(text, also), key=lambda m: m.name),
        follow_ups=sorted(extract_follow_ups(text), key=lambda f: (f.who, f.ordinal)),
        red_flags=sorted(extract_red_flags(text), key=lambda r: r.symptom),
        restrictions=sorted(extract_restrictions(text, also), key=lambda r: r.activity),
        lines=read_lines(text, also), text=given, written=text, before=before, also=also,
    )
    facts.sources = _sources(text, facts)
    facts.lines = [replace(line, facts=frozenset(facts.sources.get(line.sentence, ())))
                   for line in facts.lines]
    return facts
