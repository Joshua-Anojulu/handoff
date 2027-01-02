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
        if self.unit == other.unit == CLOCK and min(self.value, other.value) < 0:       # "2:15", and "2:15 PM"
            return abs(self.value) % 720 == abs(other.value) % 720 and "".join({self.side, other.side}) in ("", "<", ">")
        return (abs(self.value - other.value) < (0.11 if self.unit == "F" else 1e-6)
                and (self.unit == other.unit or "" in (self.unit, other.unit))      # "over 300" and "over 300 mg/dL"
                and (not self.side or not other.side or self.side == other.side))

    @property
    def daily(self) -> bool:
        return self.value == 1 and self.unit == "per day"

    def __str__(self) -> str:
        return self.said or f"{self.value:g} {self.unit}"


CLOCK = "o'clock"                 # minutes since midnight, below zero if nobody says which half of the day
# Units that say where or when. A text may leave the last ones out, but where both have one it has to be the same.
SIDES = ("left", "right")
HOW_MANY = ("in all", "refills")          # what the pharmacy hands out, wherever the text says it
IF_BOTH_SAY = ("time of day", "weekday", "which meal", "all the time or not", "before or after", "which dose", "on and off", *HOW_MANY, "day number")
AT_A_SUGAR = "units at "         # the same for the lines of a sliding scale, each with its own number behind it
OF_A_DOSE = ("mg", "units", "mEq", "mL", "%", "tablets", "puffs", "drops", "sprays", "per day", "per week", "hours apart",
             "days apart", "time of day", "which meal")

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
    (r"tablets?|pills?|capsules?|caplets?|tabs?|caps?", "tablets", 1), (r"doses?|(?:more\s+)?(?:(?:hepatitis\s+[AB]|HPV|MMR|COVID\S*|rabies|allergy|insulin)\s+)?(?:shots?|injections?)|blows?|times(?=\s*(?:[.,;)]|$))", "doses", 1),
    (r"puffs?|inhalations?", "puffs", 1), (r"drops?|gtts?", "drops", 1), (r"sprays?", "sprays", 1),
    (r"(?:(?:alcoholic|standard)\s+)?drinks?", "drinks", 1), (r"servings?", "servings", 1), (r"sessions?", "sessions", 1), (r"cigarettes?", "cigarettes", 1),
    (r"(?:(?:loose|soft|watery)\s+)?(?:stools?|poops?|bowel\s+movements?)", "stools", 1),
    (r"cups?", "cups", 1), (r"glass(?:es)?", "glasses", 1), (r"bottles?", "bottles", 1), (r"steps?", "steps", 1),
    (r"pillows?", "pillows", 1), (r"pads?", "pads", 1), (r"staples?", "staples", 1), (r"stitch(?:es)?|sutures?", "stitches", 1),
    (r"feet|foot|ft", "feet", 1), (r"inch(?:es)?", "inches", 1), (r"miles?", "miles", 1),
    (r"pounds?|lbs?", "pounds", 1), (r"kilograms?|kilos?|kgs?", "kilograms", 1),
    (r"(?:\u00b0\s*|degrees\s+)?f|fahrenheit", "F", 1), (r"(?:\u00b0\s*|degrees\s+)?c|celsius", "C", 1),
    (r"min(?:ute)?s?", "minutes", 1), (r"h(?:ou)?rs?|h", "hours", 1),
    (r"(?:more\s+)?days?", "days", 1), (r"weeks?", "days", 7), (r"months?", "days", 30), (r"years?", "days", 365),
)
_DAYS = {"day": 1.0, "week": 7.0, "month": 30.0}
_PERIOD = {"hourly": "hour", "monthly": "month", "daily": "day", "morning": "day", "night": "day", "nightly": "day", "evening": "day",
           "weekly": "week"}                # everything else is its own name
_EACH = r"(?:an?|per|each|every|in\s+(?:an?|one|1|any)|the\s+next)"
_TIME = r"minute|hour|day|morning|night|evening|week|month"

_WEEKDAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
_WEEKDAY = r"(?:mon|tues|wednes|thurs|fri|satur|sun)day"
_MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
_MONTH = (r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?"
          r"|nov(?:ember)?|dec(?:ember)?)")

# The first reading knows these wordings too.
_ANOTHER_DOSE = (r"\s+(?:(?:\d[\d.,/]*|half|one|two|three)\s+(?:mg|mcg|g|units?|ml|tablets?|capsules?|pills?|puffs?|drops?|sprays?|at|in\s+the)\b"
                 r"|(?:the|your)\s+(?:[\w-]+\s+){1,3}?(?:in\s+the|at)\b)")
# not "at 4 in the morning"
ONCE_A_DAY = rf"(?<!\bat \d )(?<!\bat \d\d )\bin\s+the\s+(?:morning|evening)\b(?!\s+(?:and|or)\b(?!{_ANOTHER_DOSE}))(?<!and in the evening)(?<!or in the evening)"
AT_BEDTIME = r"\b(?:at\s+bedtime|(?:before|when)\s+(?:you\s+go\s+to\s+)?(?:bed|sleep))\b"
WITH_EACH_MEAL = r"\bwith\s+(?:each|every)(?:\s+of\s+(?:your|the)\s+(?:three|3))?\s+meals?\b"
ONE_WEEKDAY = rf"\bevery\s+{_WEEKDAY}\b(?!\s*(?:,|and|&)\s*(?:and\s+)?{_WEEKDAY})"       # "every Sunday" is weekly


def _number(token: str) -> float:
    token = token.lower().replace(",", "")
    return 0.0 if token in ("no", "none", "zero") else float(_COUNT[token]) if token in _COUNT else float(token)


def _pace(word: str) -> str:
    return f"per {_PERIOD.get(word.lower(), word.lower())}"


def _gap(g: dict) -> tuple[float, str]:
    """"Every 6 hours", and "every 7 days", which is once a week."""
    value, period = _number(g["high"] or g["low"]), {"h": "hour", "d": "day", "w": "week"}[g["period"][0].lower()]
    once = None if g["high"] else {(24, "hour"): "day", (1, "day"): "day", (7, "day"): "week", (1, "week"): "week"}.get((value, period))
    return (1.0, f"per {once}") if once else (value, f"{period}s apart")


def _each(g: dict) -> tuple[float, str]:
    """"3 pounds in one week" is a pace. "See us in one week" is a date."""
    if g["alone"] and g["each_of"].lower() in ("week", "month") and re.match(r"in\s+(?:one|1)\b", g["each"], re.I):
        return _DAYS[g["each_of"].lower()], "days"
    return 1.0, _pace(g["each_of"])


def _clock(g: dict) -> tuple[float, str]:
    """"2:15 PM", "14:15", "noon". Without an AM or PM, "9:30" may be either, and "09:30" is the morning."""
    if g["clock_word"]:
        return 0.0 if g["clock_word"].lower() == "midnight" else 720.0, CLOCK
    hour, minute = (g["clock_h"] or g["clock_24"] or g["clock_o"]).lower(), int(g["clock_m"] or g["clock_60"] or 0)
    value = _number(hour) * 60 + minute
    if g["half"]:
        return value % 720 + (720 if g["half"].lower() == "p" else 0), CLOCK
    return value if g["clock_24"] and (hour[0] == "0" or value >= 780) else -value, CLOCK


def _share(text: str) -> float:
    """"Empty it when it is half full"."""
    words = {"half": "1/2", "a third": "1/3", "one third": "1/3", "two thirds": "2/3"}
    over, _, under = words.get(text.replace("-", " "), text).partition("/")
    return int(over) / int(under) if under else 1.0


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
    # "8 tablets in 24 hours" is a pace, and so is "in any 24 hours". "You may shower in 24 hours" is tomorrow.
    "full_day": (r"\bin\s+(?P<any>any\s+|a\s+|one\s+)?24\s+hours\b", lambda g: (1.0, "days" if g["first"] and not g["any"] else "per day")),
    "always": (r"\b(?:continuous(?:ly)?|all\s+the\s+time|at\s+all\s+times|around\s+the\s+clock|24\s+hours\s+a\s+day|(?:all\s+)?day\s+and\s+(?:all\s+)?night)\b",
               lambda g: (1.0, "all the time or not")),
    "half_time": (r"\b(?:only\s+(?:wear\s+\w+\s+\w+\s+)?(?:at|during\s+the|in\s+the)\s+(?P<only_night>night)|(?P<night_only>nights?|bedtime)\s+only"
                  r"|only\s+(?:during|in|by)\s+(?:the\s+)?day(?:time)?|day(?:time|s)?\s+only)\b",
                  lambda g: (0.25 if g["only_night"] or g["night_only"] else 0.5, "all the time or not")),
    "at_need": (r"\b(?:as\s+needed|p\.?r\.?n\b\.?|(?:if|when(?:ever)?)\s+(?:(?:you|he|she|they|(?:your|the)\s+(?:little\s+one|child|baby|son|daughter))\s+needs?\s+(?:it|them|to)|needed))(?!\w)",
                lambda g: (0.0, "all the time or not")),
    "floor": (r"\b(?:(?:tower|building|wing|suite|center|clinic)\b[^.;\d]{0,15}?\blevel|floor)\s+(?P<floor_of>\d{1,2})\b|\b(?P<floor_nth>\d{1,2}(?=st|nd|rd|th)|first|second|third|fourth|fifth|sixth)(?:st|nd|rd|th)?\s+floor\b",
              lambda g: (float(g["floor_of"] or {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6}.get(g["floor_nth"].lower(), g["floor_nth"])), "floor")),
    "at_night": (r"\bat\s+night\b(?!\s+only\b)", lambda g: (2.0, "time of day")),
    "daytime": (r"\bin\s+the\s+daytime\b", lambda g: (0.5, "time of day")),
    "age": (r"\bage\s+(?:of\s+)?(?P<age_of>\d{1,2})\b", lambda g: (float(g["age_of"]) * 365, "days")),
    "day_no": (r"\bday\s+(?:number\s+)?(?P<day_no_of>\d{1,3})\b(?!\s+of\s+life)", lambda g: (float(g["day_no_of"]), "day number")),
    "nth": (r"\b(?P<which>first|1st|second|2nd|third|3rd|fourth|4th)(?=\s+(?:dose|one|tablet|pill|spray|puff|shot)\b)",
            lambda g: ({"f": 1.0, "1": 1.0, "s": 2.0, "2": 2.0, "t": 3.0, "3": 3.0, "4": 4.0}[g["which"][0].lower()
                       if g["which"].lower() != "fourth" else "4"], "which dose")),
    "both_sides": (rf"\b(?:either|both|each)(?=[\s-]+(?:of\s+your\s+)?(?:\w+\s+)?{PARTS}\b)", lambda g: (1.0, "left")),
    "clock": (r"(?<![\d:.])(?:(?P<clock_h>1[0-2]|0?[1-9])(?::(?P<clock_m>[0-5]\d))?\s*(?P<half>[ap])(?:m\b|\.\s?m\b\.?)"
              r"|(?P<clock_24>[01]?\d|2[0-3]):(?P<clock_60>[0-5]\d)(?![\d:])"
              rf"|(?P<clock_o>1[0-2]|[1-9]|{'|'.join(_COUNT)})\s+o'?clock\b)|\b(?P<clock_word>noon|midday|midnight)\b", _clock),
    "phone": (r"(?<![\w.-])(?:\+?1[\s.-]?)?(?P<digits>\(?\d{3}\)?[\s.-]?\d{3}[\s.-]\d{4}|\d{3}[.-]\d{4}|0\d{2,4}[\s-]\d{3,4}[\s-]?\d{3,4})(?![\w-])",
              lambda g: (float(re.sub(r"\D", "", g["digits"])), "phone number")),
    "line": (r"\b(?:(?P<which_line>extension|ext|room|rm|suite|pager|ward|gate)\.?\s*#?|(?:call|dial|ring|phone)\s+(?!911\b|999\b|112\b|000\b))(?P<line_no>\d{2,5})\b(?!\s*[-.]?\d|\s*(?:times?|days?|hours?|h\b|weeks?|minutes?|mg|ml))",
             lambda g: (float(g["line_no"]), {"ext": "extension", "rm": "room"}.get((g["which_line"] or "phone number").lower(), (g["which_line"] or "phone number").lower()))),
    "on_off": (rf"\b(?P<on>\d+)\s*(?:min(?:ute)?s?|hours?)\s+on\b[^.;\d]{{0,20}}?(?P<off>\d+)\s*(?:min(?:ute)?s?|hours?)\s+off\b",
               lambda g: (float(g["on"]) * 1000 + float(g["off"]), "on and off")),
    "supply": (r"(?:(?<![\w&])#\s?|\b(?:dispense|disp|quantity|qty)\b[\s:#]*|\byou(?:'ll|'re|\s+will|\s+are)?\s+(?:get|got|getting|have|receive)\s+(?!\d[\d.,]*\s*(?:mg|mcg|g|ml|units?)\b)(?=\d+\s+(?:[\w-]+\s+){0,3}?(?:pills?|tablets?|capsules?|of\s+them)\b))(?P<supply_of>\d+)(?:\s*(?:tablets?|tabs?|capsules?|caps?|pills?))?\b(?![.,/]\d)",
               lambda g: (float(g["supply_of"]), "in all")),
    "refills": (rf"\b(?P<refills_left>no|zero|{NUMBER})\s+(?:more\s+)?refills?\b|\brefills?\s*:?\s*x?\s*(?P<refills_of>\d+|none)\b(?:\s+times?\b)?"
                rf"|\brefill(?:ed)?\s+(?:(?:it|them|this)\s+)?(?:up\s+to\s+)?(?P<refills_times>{NUMBER})\b(?:\s+(?:more\s+)?times?\b)?"
                r"|\b(?:not|cannot|can't)\s+(?:be\s+)?refill(?:ed)?\b",
                lambda g: (_number(g["refills_left"] or g["refills_of"] or g["refills_times"] or "no"), "refills")),
    # "250/50 mcg" and "over 160/100"
    "pair": (r"(?<![\d/.])(?!1/[2-8]\b)(?P<one>\d+(?:\.\d+)?)/(?P<two>\d+(?:\.\d+)?)(?![\d/])",
             lambda g: (float(g["one"]) * 1000 + float(g["two"]), "pair")),
    "counted": (rf"(?<![\d.])(?<![A-Za-z])(?P<count>{NUMBER})\s*(?P<unit>"
                + "|".join(pattern for pattern, _, _ in _UNITS) + r")(?![A-Za-z])", _counted),
    "each": (rf"\b{_EACH}\s+(?P<each_of>{_TIME})\b", _each),
    "every": (r"\b(?:daily|weekly|monthly|hourly|nightly)\b", lambda g: (1.0, _pace(g["every"]))),
    "bedtime": (AT_BEDTIME, lambda g: (1.0, "per day")),
    "next": (r"\b(?:next\s+(?P<next_what>week|month)|tomorrow)\b", lambda g: (_DAYS[(g["next_what"] or "day").lower()], "days")),
    "other": (r"\bevery\s+other\s+(?P<other_what>day|week)\b", lambda g: (2.0, f"{g['other_what'].lower()}s apart")),
    "one_weekday": (ONE_WEEKDAY, lambda g: (1.0, "per week")),
    "weekday": (rf"\b{_WEEKDAY}s?\b", lambda g: (float(_WEEKDAYS.index(g["weekday"][:3].lower())), "weekday")),
    "with_meals": (WITH_EACH_MEAL, lambda g: (3.0, "per day")),
    "once": (ONCE_A_DAY, lambda g: (1.0, "per day")),
    "date": (rf"\b(?P<month>{_MONTH})\.?\s+(?P<day>\d\d?)(?:st|nd|rd|th)?\b",
             lambda g: (100.0 * _MONTHS.index(g["month"][:3].lower()) + int(g["day"]), "date")),
    "in_month": (rf"\b(?:in|until|till|by|through|since|next)\s+(?P<month_of>{_MONTH})\b(?!\.?\s+\d)", lambda g: (float(_MONTHS.index(g["month_of"][:3].lower())), "month")),
    "meal": (r"\b(?P<when>before|after)\s+(?:(?:each|every|your|the|a|all)\s+)*"
             r"(?:meals?|food|eating|you\s+eat(?!\s+or\s+drink)|breakfast|lunch|dinner|supper)\b", lambda g: (1.0, f"{g['when'].lower()} meals")),
    "which_meal": (r"\bwith\s+(?:(?:your|the|an?)\s+)*(?:breakfast|lunch|dinner|supper|(?:morning|evening)\s+meal)\b",
                   lambda g: (_meal(g["which_meal"]), "which meal")),
    "which_side": (rf"\b(?:left|right)(?=[\s-]+(?:(?:or|and)\s+(?:(?:your|the)\s+)?(?:left|right)[\s-]+)?(?:\w+\s+)?{PARTS}\b)", lambda g: (1.0, g["which_side"].lower())),
    # "Goal 2-3" and "it should be between 2 and 3"
    "range": (r"\b(?:goal|target|aim\w*|range|keep|should\s+be|stay|between)\b[^.;,\d]{0,25}?(?P<from>\d+(?:\.\d+)?)\s*(?:-|\u2013|to\b|and\b)"
              r"\s*(?P<to>\d+(?:\.\d+)?)(?![\w/%-]|\.\d)", lambda g: (float(g["from"]) * 1000 + float(g["to"]), "range")),
    "full": (r"\b(?P<share>half|(?:a|one)[\s-]+third|two[\s-]+thirds|[1-3]/[2-4]|completely|totally|all\s+the\s+way)[\s-]+full\b",
             lambda g: (_share(g["share"].lower()), "full")),
    "bare": (r"(?:(?<=\bover )|(?<=\babove )|(?<=\bbelow )|(?<=\bunder )|(?<=\bthan )|(?<=\bleast )|(?<=\bmost ))"
             r"(?P<number>\d+(?:\.\d+)?|three|four|five|six|seven|eight|nine|ten|twelve)(?![\w/%]|[.,]\d)", lambda g: (_number(g["number"]), "")),     # "a pulse below 55"
}
_AMOUNT_RE = re.compile("|".join(f"(?P<{name}>{pattern})" for name, (pattern, _) in _KINDS.items()), re.I)

_OVER = r"over|above|(?:more|greater|higher|longer|bigger|larger)\s+than|exceeds?|at\s+least|minimum(?:\s+of)?|after"
_UNDER = (r"under|below|(?:less|fewer|lower|closer|nearer|sooner|earlier)\s+than|falls?\s+below|at\s+most|up\s+to|max(?:imum)?(?:\s+of)?"
          r"|limit(?:\s+\w+){0,2}\s+to|restrict(?:\s+\w+){0,3}\s+to|restriction(?:\s+(?:of|to)|:)?|within|before")
_SIDE_RE = re.compile(rf"(?:\b(?P<over>{_OVER})|\b(?P<under>{_UNDER}))\s+$", re.I)
_BEFORE_OR_AFTER = re.compile(r"\s+(before|after)\b", re.I)
_WAITS = re.compile(r"\bwait\s+(?:at\s+least\s+|for\s+){0,2}$", re.I)          # "wait 24 hours before you drive" is no "24 hours before"
_MORNING = re.compile(r"\bmorning\b", re.I)
# "151-200: 2 units", "if it is over 300, take 8 units", "2 units for 151 to 200"
_SUGAR = r"(?P<{0}>over\s+\d{{2,3}}|above\s+\d{{2,3}}|\d{{2,3}}(?=\s*(?:-|\u2013|to)\s*\d{{2,3}}))(?:\s*(?:-|\u2013|to)\s*(?P<{0}_end>\d{{2,3}}))?(?:\s*mg/dl)?"
_SCALE = re.compile(rf"\b{_SUGAR.format('at')}\s*(?:[:=,]|\u2192)*\s*(?:(?:take|give|inject|use|is|gets?|you\s+need)\s+)*(?P<units>\d+)\s*(?:u|units?)\b"
                    rf"|\b(?P<units2>\d+)\s*(?:u|units?)\s+(?:for|if|when|at)\s+(?:(?:it|your|blood|sugar|is|a|reading|of)\s+)*{_SUGAR.format('at2')}", re.I)
_NIGHT = re.compile(r"\b(?:evening|night(?:ly)?|bed(?:time)?|sleep|QHS)\b", re.I)


def amounts_in(text: str, scopes: list[tuple[int, int]] = ()) -> tuple[Amount, ...]:
    """`scopes`: the stretches of text under a "not", because "not more than" is "at most"."""
    out, end = [], 0
    for m in _AMOUNT_RE.finditer(text):
        before, g = text[end:m.start()], m.groupdict()
        end = m.end()
        value, unit = _KINDS[m.lastgroup][1]({**g, "first": not out, "alone": not out or before.strip(" ()") != ""})
        if unit.startswith("per ") and out and out[-1].unit in ("pounds", "kilograms") and not before.strip(" /"):
            unit = f"{out[-1].unit} {unit}"            # "3 pounds in one day", and not how often to step on the scale
        side = _SIDE_RE.search(text[:m.start()])
        said = text[side.start() if side else m.start():m.end()].strip()
        sign = "" if not side else ">" if side["over"] else "<"
        if sign and any(a <= side.start() < b or a <= m.start() <= b and side.start() <= a for a, b in scopes):
            sign = "<" if sign == ">" else ">"
        if g["high"]:
            out.append(Amount(_number(g["low"]), unit, said=m.group()))
        out.append(Amount(value, unit, sign, said))
        if g["on"] or g["supply"]:                    # "20 minutes on, 40 minutes off", and "dispense 20 tablets"
            out += amounts_in(re.sub(r"\s+(?:on|off)\b", "", said) if g["on"] else re.sub(r"^[^\d]*", "", said))
        if unit == "per day" and (_MORNING.search(said) or _NIGHT.search(said)):
            out.append(Amount(1.0 if _MORNING.search(said) else 2.0, "time of day", said=said))
        if g["meal"] and re.search(r"breakfast|lunch|dinner|supper", said, re.I):
            out.append(Amount(_meal(said), "which meal", said=said))
        if g["both_sides"]:
            out.append(Amount(1.0, "right", said=said))
        if g["counted"] and unit in ("minutes", "hours", "days") and (turn := _BEFORE_OR_AFTER.match(text, m.end())) and not _WAITS.search(text, 0, m.start()):
            out.append(Amount(0.0 if turn[1].lower() == "before" else 1.0, "before or after", said=f"{said} {turn[1]}"))
        if g["one_weekday"]:
            out.append(Amount(float(_WEEKDAYS.index(said.lower().split()[-1][:3])), "weekday", said=said))
    for m in _SCALE.finditer(text):
        at = re.sub(r"over\s+|above\s+", ">", (m["at"] or m["at2"]).lower())
        out.append(Amount(float(m["units"] or m["units2"]), AT_A_SUGAR + at, said=m.group()))
        if end := m["at_end"] or m["at2_end"]:
            out.append(Amount(float(end), f"{AT_A_SUGAR}the end of {at}", said=m.group()))
    return tuple(dict.fromkeys(out))
