"""Every amount in a sentence: a number with its unit, and whether it is "over" or "under" it.

Both texts are read by the same table, so two ways to say one amount come out as
one: "72 hours" and "3 days", "QHS" and "at bedtime", "38 C" and "100.4 F". What
has no number and still must not change is in the table too: which side, before
or after a meal, which day.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Amount:
    value: float
    unit: str
    side: str = ""            # ">" over, "<" under, "" neither
    said: str = field(default="", compare=False)      # as the text has it

    def agrees(self, other: "Amount") -> bool:
        return (abs(self.value - other.value) < (0.11 if self.unit == "F" else 1e-6)
                and (self.unit == other.unit or "" in (self.unit, other.unit))      # "over 300" and "over 300 mg/dL"
                and (not self.side or not other.side or self.side == other.side))

    @property
    def daily(self) -> bool:
        return self.value == 1 and self.unit == "per day"

    def __str__(self) -> str:
        return self.said or f"{self.value:g} {self.unit}"


# Units that say where or when. A text may leave the last three out, but where both have one it has to be the same.
SIDES = ("left", "right")
IF_BOTH_SAY = ("time of day", "weekday", "which meal")

PARTS = (r"(?:arm|armpit|axilla|ankle|breast|calf|cheek|chest|ear|elbow|eye|eyebrow|finger|flank|foot|forearm|groin|hand|heel|hip|jaw"
         r"|kidney|knee|leg|lung|neck|nostril|shoulder|side|temple|thigh|thumb|toe|wrist)s?")

_COUNT = {"half": 0.5, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
          "ten": 10, "twelve": 12, "once": 1, "twice": 2}
NUMBER = r"(?:\d+(?:,\d{3})*(?:\.\d+)?|" + "|".join(_COUNT) + r")"

# (pattern after the number, what it is counted in, factor). Hours that make whole days are counted in days.
_UNITS = (
    (r"mg/dl", "mg/dL", 1), (r"mmol/l", "mmol/L", 1),
    (r"mcg|micrograms?|\u00b5g", "mg", 0.001), (r"mg|milligrams?", "mg", 1), (r"g|grams?", "mg", 1000),
    (r"meq", "mEq", 1), (r"(?:international\s+)?units?|iu", "units", 1), (r"%|percent", "%", 1),
    (r"ml|millilit(?:er|re)s?", "mL", 1), (r"teaspoons?|tsp", "mL", 5), (r"tablespoons?|tbsp", "mL", 15),
    (r"lit(?:er|re)s?|l", "litres", 1), (r"ounces?|oz", "ounces", 1),
    (r"tablets?|pills?|capsules?|caplets?|tabs?|caps?", "tablets", 1), (r"doses?", "doses", 1),
    (r"puffs?|inhalations?", "puffs", 1), (r"drops?|gtts?", "drops", 1), (r"sprays?", "sprays", 1),
    (r"cups?", "cups", 1), (r"glass(?:es)?", "glasses", 1), (r"bottles?", "bottles", 1), (r"steps?", "steps", 1),
    (r"pillows?", "pillows", 1), (r"pads?", "pads", 1),
    (r"pounds?|lbs?", "pounds", 1), (r"kilograms?|kgs?", "kilograms", 1),
    (r"(?:\u00b0\s*|degrees\s+)?f|fahrenheit", "F", 1), (r"(?:\u00b0\s*|degrees\s+)?c|celsius", "C", 1),
    (r"min(?:ute)?s?", "minutes", 1), (r"h(?:ou)?rs?|h", "hours", 1),
    (r"(?:more\s+)?days?", "days", 1), (r"weeks?", "days", 7), (r"months?", "days", 30), (r"years?", "days", 365),
)
_DAYS = {"day": 1.0, "week": 7.0, "month": 30.0}
_PERIOD = {"hourly": "hour", "daily": "day", "morning": "day", "night": "day", "nightly": "day", "evening": "day",
           "weekly": "week"}                # everything else is its own name
_EACH = r"(?:an?|per|each|every|in\s+(?:an?|one|any)|the\s+next)"
_TIME = r"minute|hour|day|morning|night|evening|week|month"

_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?"
          r"|nov(?:ember)?|dec(?:ember)?)")

# The first reading knows these wordings too.
ONCE_A_DAY = r"\bin\s+the\s+(?:morning|evening)\b(?!\s+(?:and|or)\b)(?<!and in the evening)(?<!or in the evening)"
AT_BEDTIME = r"\b(?:at\s+bedtime|(?:before|when)\s+(?:you\s+go\s+to\s+)?(?:bed|sleep))\b"
WITH_EACH_MEAL = r"\bwith\s+(?:each|every)(?:\s+of\s+(?:your|the)\s+(?:three|3))?\s+meals?\b"
ONE_WEEKDAY = rf"\bevery\s+{_WEEKDAY}\b(?!\s*(?:,|and|&)\s*(?:and\s+)?{_WEEKDAY})"       # "every Sunday" is weekly


def _number(token: str) -> float:
    token = token.lower().replace(",", "")
    return float(_COUNT[token]) if token in _COUNT else float(token)


def _pace(word: str) -> str:
    return f"per {_PERIOD.get(word.lower(), word.lower())}"


def _gap(g: dict) -> tuple[float, str]:
    """"Every 6 hours", and "every 7 days", which is once a week."""
    value, period = _number(g["high"] or g["low"]), {"h": "hour", "d": "day", "w": "week"}[g["period"][0].lower()]
    once = None if g["high"] else {(24, "hour"): "day", (1, "day"): "day", (7, "day"): "week", (1, "week"): "week"}.get((value, period))
    return (1.0, f"per {once}") if once else (value, f"{period}s apart")


def _each(g: dict) -> tuple[float, str]:
    """"3 pounds in one week" is a pace. "See us in one week" is a date."""
    if g["alone"] and g["each_of"].lower() in ("week", "month") and re.match(r"in\s+one\b", g["each"], re.I):
        return _DAYS[g["each_of"].lower()], "days"
    return 1.0, _pace(g["each_of"])


def _meal(text: str) -> float:
    return 1.0 if re.search(r"breakfast|morning", text, re.I) else 2.0 if re.search("lunch", text, re.I) else 3.0


def _counted(g: dict) -> tuple[float, str]:
    unit, factor = next((name, by) for pattern, name, by in _UNITS if re.fullmatch(pattern, g["unit"], re.I))
    value = _number(g["count"]) * factor
    if unit == "C":
        return value * 1.8 + 32, "F"                    # 38 C is 100.4 F
    return (value / 24, "days") if unit == "hours" and value % 24 == 0 else (value, unit)


# name: (pattern, what it comes to). Where two fit at one place, the first one counts.
_KINDS = {
    "short": (r"\b(?:QD|BID|TID|QID|QHS)\b",
              lambda g: ({"BID": 2.0, "TID": 3.0, "QID": 4.0}.get(g["short"].upper(), 1.0), "per day")),
    "gap": (rf"(?:\bq|\bevery\s+)(?P<low>{NUMBER})(?:\s*(?:-|to)\s*(?P<high>{NUMBER}))?\s*(?P<period>h(?:ours?)?|days?|weeks?)\b",
            _gap),
    "times": (rf"\b(?P<how_many>{NUMBER})(?:\s+times)?\s+(?:{_EACH}\s+(?P<per>{_TIME})|(?P<ly>daily|weekly|hourly))\b",
              lambda g: (_number(g["how_many"]), _pace(g["per"] or g["ly"]))),
    "full_day": (r"\bin\s+(?:any\s+)?24\s+hours\b", lambda g: (1.0, "per day")),
    # "250/50 mcg" and "over 160/100"
    "pair": (r"(?<![\d/.])(?!1/[2-8]\b)(?P<one>\d+(?:\.\d+)?)/(?P<two>\d+(?:\.\d+)?)(?![\d/])",
             lambda g: (float(g["one"]) * 1000 + float(g["two"]), "pair")),
    "counted": (rf"(?<![\d.])(?<![A-Za-z])(?P<count>{NUMBER})\s*(?P<unit>"
                + "|".join(pattern for pattern, _, _ in _UNITS) + r")(?![A-Za-z])", _counted),
    "each": (rf"\b{_EACH}\s+(?P<each_of>{_TIME})\b", _each),
    "every": (r"\b(?:daily|weekly|hourly|nightly)\b", lambda g: (1.0, _pace(g["every"]))),
    "bedtime": (AT_BEDTIME, lambda g: (1.0, "per day")),
    "next": (r"\b(?:next\s+(?P<next_what>week|month)|tomorrow)\b", lambda g: (_DAYS[(g["next_what"] or "day").lower()], "days")),
    "other": (r"\bevery\s+other\s+(?P<other_what>day|week)\b", lambda g: (2.0, f"{g['other_what'].lower()}s apart")),
    "one_weekday": (ONE_WEEKDAY, lambda g: (1.0, "per week")),
    "weekday": (rf"\b{_WEEKDAY}s?\b", lambda g: (float(_WEEKDAYS.index(g["weekday"][:3].lower())), "weekday")),
    "with_meals": (WITH_EACH_MEAL, lambda g: (3.0, "per day")),
    "once": (ONCE_A_DAY, lambda g: (1.0, "per day")),
    "date": (rf"\b(?P<month>{_MONTH})\.?\s+(?P<day>\d\d?)(?:st|nd|rd|th)?\b",
             lambda g: (100.0 * _MONTHS.index(g["month"][:3].lower()) + int(g["day"]), "date")),
    "meal": (r"\b(?P<when>before|after)\s+(?:(?:each|every|your|the|a|all)\s+)*"
             r"(?:meals?|food|eating|you\s+eat(?!\s+or\s+drink)|breakfast|lunch|dinner|supper)\b", lambda g: (1.0, f"{g['when'].lower()} meals")),
    "which_meal": (r"\bwith\s+(?:(?:your|the|an?)\s+)*(?:breakfast|lunch|dinner|supper|(?:morning|evening)\s+meal)\b",
                   lambda g: (_meal(g["which_meal"]), "which meal")),
    "which_side": (rf"\b(?:left|right)(?=[\s-]+(?:\w+\s+)?{PARTS}\b)", lambda g: (1.0, g["which_side"].lower())),
    "bare": (r"(?:(?<=\bover )|(?<=\babove )|(?<=\bbelow )|(?<=\bunder )|(?<=\bthan )|(?<=\bleast )|(?<=\bmost ))"
             r"(?P<number>\d+(?:\.\d+)?)(?![\w/%]|[.,]\d)", lambda g: (float(g["number"]), "")),     # "a pulse below 55"
}
_AMOUNT_RE = re.compile("|".join(f"(?P<{name}>{pattern})" for name, (pattern, _) in _KINDS.items()), re.I)

_OVER = r"over|above|(?:more|greater|higher|longer|bigger|larger)\s+than|exceeds?|at\s+least|minimum(?:\s+of)?|after"
_UNDER = (r"under|below|(?:less|fewer|lower)\s+than|falls?\s+below|at\s+most|up\s+to|max(?:imum)?(?:\s+of)?"
          r"|limit(?:\s+\w+){0,2}\s+to|restrict(?:\s+\w+){0,3}\s+to|restriction(?:\s+(?:of|to)|:)?|within|before")
_SIDE_RE = re.compile(rf"(?:\b(?P<over>{_OVER})|\b(?P<under>{_UNDER}))\s+$", re.I)
_MORNING = re.compile(r"\bmorning\b", re.I)
_NIGHT = re.compile(r"\b(?:evening|night(?:ly)?|bed(?:time)?|sleep|QHS)\b", re.I)


def amounts_in(text: str, scopes: list[tuple[int, int]] = ()) -> tuple[Amount, ...]:
    """`scopes`: the stretches of text under a "not", because "not more than" is "at most"."""
    out, end = [], 0
    for m in _AMOUNT_RE.finditer(text):
        before, g = text[end:m.start()], m.groupdict()
        end = m.end()
        value, unit = _KINDS[m.lastgroup][1]({**g, "alone": not out or before.strip(" ()") != ""})
        side = _SIDE_RE.search(text[:m.start()])
        said = text[side.start() if side else m.start():m.end()].strip()
        sign = "" if not side else ">" if side["over"] else "<"
        if sign and any(a <= side.start() < b or a <= m.start() <= b and side.start() <= a for a, b in scopes):
            sign = "<" if sign == ">" else ">"
        if g["high"]:
            out.append(Amount(_number(g["low"]), unit, said=m.group()))
        out.append(Amount(value, unit, sign, said))
        if unit == "per day" and (_MORNING.search(said) or _NIGHT.search(said)):
            out.append(Amount(1.0 if _MORNING.search(said) else 2.0, "time of day", said=said))
        if g["meal"] and re.search(r"breakfast|lunch|dinner|supper", said, re.I):
            out.append(Amount(_meal(said), "which meal", said=said))
        if g["one_weekday"]:
            out.append(Amount(float(_WEEKDAYS.index(said.lower().split()[-1][:3])), "weekday", said=said))
    return tuple(dict.fromkeys(out))
