"""Shorthand, written out.

A note says "APAP 650 mg q6h PRN HA" and a plain text says "650 mg of
acetaminophen every 6 hours if you have a headache". Both texts go through this
module before anything is read, so that two ways to write one instruction
become one way. What the checker quotes is the sentence as it was.

Like the units in `extract.py`, every rule here makes the measured error rate
lower. So each is a plain equivalence that a pharmacist would accept: a letter
for its word, a sign for its meaning, "every 72 hours" for "every 3 days". What
is ambiguous stays as it is, like "D/C meds", which is "stop these" in one note
and "go home with these" in the next.
"""
from __future__ import annotations

import re
from functools import lru_cache

# ---------------------------------------------------------------------------
# numbers

_ONES = "one two three four five six seven eight nine".split()
_TEENS = ("eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen", "seventeen", "eighteen", "nineteen")
_TENS = ("twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety")
# The small ones are read everywhere, and "two" also means "double" and "twice". So only the others become digits.
_COUNT = {**{word: n for n, word in enumerate(_TEENS, 11)}, **{word: 10 * n for n, word in enumerate(_TENS, 2)},
          **{f"{ten}{gap}{one}": 10 * n + m for n, ten in enumerate(_TENS, 2) for m, one in enumerate(_ONES, 1)
             for gap in "- "}}
_N = r"(?:\d+(?:\.\d+)?|a|an|one|two|three|four|five|six|seven|eight|nine|ten)"

_UNIT = {"min": "minute", "h": "hour", "d": "day", "w": "week", "mo": "month"}
_MIN, _HOUR, _DAY = r"min(?:ute)?s?", r"h(?:ou)?rs?|h", r"days?|d"
_WEEK, _MONTH = r"w(?:ee)?ks?|w", r"months?|mos?"
_TIME = rf"(?:(?P<min>{_MIN})|(?P<h>{_HOUR})|(?P<d>{_DAY})|(?P<w>{_WEEK})|(?P<mo>{_MONTH}))\b"


_MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November",
           "December")
_SIDE = {"D": "the right", "S": "the left", "U": "each"}
_DAYS = {"Mo": "Mondays", "Tu": "Tuesdays", "We": "Wednesdays", "Th": "Thursdays", "Fr": "Fridays", "Sa": "Saturdays",
         "Su": "Sundays"}
_DAY_3 = r"(?:Mon|Tues?|Wed|Thu(?:rs?)?|Fri|Sat|Sun)\b"


def _period(m: re.Match) -> str:
    return next(_UNIT[name] for name in _UNIT if m[name])


def _for(m: re.Match) -> str:
    """"x7d", "x 2-4 wks"."""
    return f"for {m['a']}{' to ' + m['b'] if m['b'] else ''} {_period(m)}{'' if m['a'] == '1' and not m['b'] else 's'}"


def _every(m: re.Match) -> str:
    """"q6h", "q4-6h", "q2wks", and "q72h", which is every 3 days."""
    low, high, unit = m["a"], m["b"], _period(m)
    if not high and unit == "hour" and low.isdigit() and int(low) % 24 == 0 and int(low):
        low, unit = str(int(low) // 24), "day"
    if high:
        return f"every {low} to {high} {unit}s"
    if low in ("1", "one"):
        return f"every {unit}"
    return "every other day" if (low, unit) in (("2", "day"), ("two", "day")) else f"every {low} {unit}s"


# ---------------------------------------------------------------------------
# names and letters. Those that are also a word or a name count in capitals only.

# who to see or call
_CLINICS = {"ortho": "orthopedics", "neuro": "neurology", "onc": "oncology", "pulm": "pulmonology", "cards": "cardiology",
            "endo": "endocrinology", "peds": "pediatrics", "uro": "urology", "nephro": "nephrology", "rheum": "rheumatology",
            "derm": "dermatology", "heme": "hematology", "GI(?= (?:clinic|to|in|at|visit|follow))": "gastroenterology",
            "HF clinic": "heart failure clinic", "MFM": "high-risk pregnancy clinic", "HD": "dialysis", "XR": "x-ray"}
_MEDICINES = {
    "MTX": "methotrexate", "[Pp]red(?= taper|nisone| \\d)": "prednisone", "NPH insulin": "NPH",
    "APAP": "acetaminophen", "ASA": "aspirin", "HCTZ": "hydrochlorothiazide", "NTG": "nitroglycerin",
    "FeSO4": "ferrous sulfate", "KCl": "potassium chloride", "CaCO3": "calcium carbonate", "MgOx": "magnesium oxide",
    "TMP[-/]SMX|SMX[-/]TMP": "trimethoprim-sulfamethoxazole", "MVI": "multivitamin",
    r"PEG(?:\s*3350)?(?!\s*(?:tube|site|feed))": "polyethylene glycol", "[Aa]mox(?:icillin)?[-/ ]clav": "amoxicillin-clavulanate",
    "[Pp]olyethylene glycol 3350": "polyethylene glycol", r"[Vv]it\.? (?=[A-K]\b)": "vitamin ",
}
_CAPITALS = {
    "CP": "chest pain", "SOB": "shortness of breath", "HA": "headache", "AMS": "confusion",
    "N/V/D": "nausea, vomiting or diarrhea", "N/V": "nausea or vomiting", "BMs": "bowel movements", "BM": "bowel movement",
    "UOP": "urine output", "SBP": "top number of your blood pressure", "BP": "blood pressure", "HR": "heart rate",
    "FSBG|FSBS|BG|BS": "blood sugar", "WBAT": "put as much weight on it as is comfortable",
    "NWB": "no weight bearing", "ROM": "range of motion", "DSD": "dry sterile dressing",
    r"(units?|m[gL]) S[CQ]": r"\1 under the skin",
    "Na": "sodium", "TD": "on the skin", "NS": "normal saline", "ABD(?: pad)?": "thick pad", "ATC": "around the clock",
    "RTC": "return to clinic", "RTW": "return to work",
    r"(\d|minutes?|hours?|QD|BID|TID|QID|daily|PO|skin) AC": r"\1 before meals",
    r"(\d|minutes?|hours?|QD|BID|TID|QID|daily|PO|skin) PC": r"\1 after meals",
    "HS": "bedtime", "RUE": "right arm", "LUE": "left arm", "RLE": "right leg", "LLE": "left leg",
    r"R(?= [a-z]{3,})": "right", r"(?<!\d )(?<!\d)L(?= [a-z]{3,})": "left",
    r"(?<!itamin )(?<!Vit )(?<!vit )K(?= supplement| and Cr\b| level|-rich| \d)": "potassium",
    r"(?<=K and )Cr|(?<=potassium and )Cr": "creatinine", "Pt": "patient", "EGD": "upper endoscopy", "CXR": "chest x-ray",
    r"(BMP|CMP|CBC|LFTs?|TSH)(?! (?:blood )?test)": r"\1 blood test", r"T(?= (?:over|above|at or|below)\b)": "temperature",
}

# ---------------------------------------------------------------------------
# the rules, in the order in which they run

_RULES: list[tuple[re.Pattern, object]] = []


def _rule(pattern: str, new: object, flags: int = re.I) -> None:
    _RULES.append((re.compile(pattern, flags), new))


# Long sentences: "the patient was advised to avoid", "metformin should be held"
_rule(r"^(?:the\s+)?(?:patient|pt)\s+(?:(?:was|is|has\s+been)\s+(?:advised|instructed|told|encouraged|asked|reminded)\s+to"
      r"|should|must|will\s+need\s+to|needs?\s+to|is\s+to)\s+(?!not\b|be\b|have\s+been\b)", "")
_rule(r"^(?:the\s+)?(?:patient|pt)\s+(?:was\s+(?:advised|instructed|told)\s+not\s+to|(?:should|must|may)\s+not|is\s+not\s+to)\b",
      "do not")
_ACTIVE = {"avoided": "avoid", "stopped": "stop taking", "held": "hold", "withheld": "hold"}
_rule(r"(^|[,;]\s+(?:and\s+)?)((?:the\s+|an?\s+)?[\w-]+(?:\s+[\w-]+){0,2})\s+(?:should|must|is\s+to|are\s+to)\s+be"
      rf"\s+({'|'.join(_ACTIVE)})\b", lambda m: f"{m[1]}{_ACTIVE[m[3].lower()]} {m[2]}")
_rule(r"\band\s+(?:be\s+)?held\s+(?=if\b|for\b)", "and hold the dose ")
# "You can drive again only after the doctor has said so" is "do not drive until".
_rule(r"^you\s+(?:can|may)\s+([^,;.]+?)\s+(?:again\s+)?only\s+(?:after|when|once)\s+(?!you\s+need|needed)", r"do not \1 until ")
_rule(r"\b(\d{2,3})\s+over\s+(\d{2,3})\b", r"\1/\2")
_rule(r"\bPOD\s*#?\s*(\d+)\b", r"\1 days after surgery", 0)
_rule(r"^STOP\s+(?!taking\b|smoking\b)", "stop taking ", 0)
_rule(r"\bfasting\b", "before eating")

# "Calf pain -> ED", "any rash -> call", "40 mg x 3 d -> 30 mg x 3 d -> off"
_ARROW = r"\s*(?:\u2192|\u21d2|[-=]+>)\s*"
_rule(rf"(\b(?:d|days?|wks?|weeks?)){_ARROW}(?:off|stop)\b", r"\1, then stop")
_rule(rf"(\b(?:d|days?|wks?|weeks?)){_ARROW}(?=\d)", r"\1, then ")
_rule(rf"{_ARROW}(?:to\s+)?(?:the\s+)?(?:ED|ER|A&E)\b", ": go to the emergency room", 0)
_rule(rf"{_ARROW}(?=911\b)", ": call ")
_rule(_ARROW, ": ")
_rule(r"\u2191\s*(?=gradually|slowly|to\b|by\b)", "increase ")
_rule(r"\u2193\s*(?=gradually|slowly|to\b|by\b)", "decrease ")
_rule(r"\u2191\s*", "more ")
_rule(r"\u2193\s*", "less ")
_rule(r"(?<=[a-z]) \+ (?=[a-z])", " and ")
# British and Australian: "TDS 5/7" is three times a day for 5 days, "in 1/52" in 1 week
_rule(r"(\b(?:in|within|after|for|every|over|x)\s+)?(?<![\d/])(\d{1,2})/(7|52)\b(?!\s*/)", lambda m: (
    f"{m[1] or 'for '}{m[2]} {'day' if m[3] == '7' else 'week'}{'' if m[2] == '1' else 's'}"))
_rule(r"\bBD\b", "BID", 0)
_rule(r"\bTDS\b", "TID", 0)
_rule(r"\bQDS\b", "QID", 0)
_rule(r"\bnocte\b", "at bedtime")
_rule(r"\bmane\b", "every morning")

# "Resume 1/12." Only behind a word that asks for a day, because a fraction and two strengths look the same.
_rule(r"\b(on|until|till|by|resume|restart|start|starting|repeat|through|thru|before|after|since|due|clinic|visit|appointment"
      r"|appt|work|school|RTW|RTC)\s+(1[0-2]|0?[1-9])/(3[01]|[12]\d|0?[1-9])"
      r"(?:/(?:20)?\d\d)?\b(?!\s*(?:/|-|mg|mcg|ml|tab|pill|cap|cup|dose|of|an?|hours?|hrs?)\b)",
      lambda m: f"{m[1]} {_MONTHS[int(m[2]) - 1]} {int(m[3])}")
_rule(r"\b(?:" + "|".join(sorted(_COUNT, key=len, reverse=True)) + r")\b", lambda m: str(_COUNT[m[0].lower()]))
_rule(r"\b(one|two)\s+and\s+a\s+half\b", lambda m: "1.5" if m[1].lower() == "one" else "2.5")
_rule(r"(?<![\d/.])(\d+)\s*(?:\u00bd|\s1/2\b(?!/)|\s+and\s+a\s+half\b)", r"\1.5")
_rule(r"(?<![\d/.])1/2\b(?!/)|\u00bd|\bone[- ]half\b", "half")
_rule(r"\bhalf\s+(?:of\s+)?an\s+hour\b", "30 minutes")
_rule(r"\bhalf\s+(?:of\s+)?(?:an?|one|each)\s+(?=\w)", "half ")

_rule(r"(?<=\d)(?=(?:mg|mcg|\u00b5g|g|kg|ml|units?|meq|iu|lbs?|oz|tabs?|caps?|puffs?|gtts?)\b)", " ")
_rule(r"(?<=\d)-(?=(?:unit|mg|mcg|g|(?:milli|micro)?gram|ml|meq|lb|pound|kg|inch|min(?:ute)?|h|hr|hour|d|day|wk|week|month)\b)", " ")
_rule(r"(?<=\d)\s?u\b(?!/)", " units")
_rule(r"(?<!for )(?<!most )\b(\d+ ?(?:d|days?|wks?|weeks?|months?)) max\b", r"for at most \1")
_rule(r"\b(\d{1,2}) (Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*\b", r"\2 \1", 0)
_rule(r"\b(for|within|after)\s+an?\s+(?=(?:hour|day|week|month|year)\b)", r"\1 1 ")

# "15 mg/kg/dose (160 mg)" is 160 mg: how it was worked out is nothing to follow
_rule(r"\b\d[\d.,]*\s*(?:mg|mcg|units?)/kg(?:/\w+)?\s*\(\s*(\d[\d.,]*\s*[a-z]+)\s*\)", r"\1")
_rule(r"\b(\d[\d.,]*\s*(?:mg|mcg|units?|ml))\s*\(\s*\d[\d.,]*\s*(?:mg|mcg|units?)/kg(?:/\w+)?\s*\)", r"\1")

# signs
_rule(r"\s*(?:\u2265|>\s?=)\s*(?=\d)", " at or above ")
_rule(r"\s*(?:\u2264|<\s?=)\s*(?=\d)", " at or below ")
_rule(r"(?<![-=])\s*>\s*(?=\d)", " over ")
_rule(r"(?<![-=])\s*<\s*(?=\d)", " below ")
_rule(r"(?<=\d)\s*\u00b0\s*(?=[FC]\b)", " ")
_rule(r"(?<=\d)(?=[FC]\b(?!\.\s*\w))", " ", 0)

# how often and how long: "2x/wk", "x7d", "q72h", "qAM", "mL/24h", "lb/day"
_rule(rf"\b(\d+)\s*x\s*(?:/|per|an?|each|every)?\s*(?:{_TIME}|(?P<daily>daily)|(?P<weekly>weekly))",
      lambda m: f"{m[1]} times a {'day' if m['daily'] else 'week' if m['weekly'] else _period(m)}")
_rule(r"\bx\s*(\d+)\s*/\s*(?:" + _TIME + ")", lambda m: f"{m[1]} times a {_period(m)}")
_rule(rf"(?<![\w.])[x\u00d7]\s*(?P<a>\d+)\s*(?:(?:-|\u2013|to)\s*(?P<b>\d+)\s*)?{_TIME}", _for)
_rule(rf"\b(?:q\.?|every)\s*(?P<a>{_N})\s*(?:(?:-|\u2013|to)\s*(?P<b>{_N})\s*)?{_TIME}", _every)
_rule(r"\bq\.?\s?o\.?d\b\.?|\bevery\s+second\s+day\b|\bq\.?\s?other\s+day\b", "every other day")
_rule(r"\b(?:q|every)\s*a\.?m\b\.?|\bq\s?morning\b", "every morning")
_rule(r"\b(?:q|every)\s*p\.?m\b\.?|\bq\s?evening\b", "every evening")
_rule(r"\b(once|twice|\w+[- ]times)-a-(day|week|month)\b", r"\1 a \2")
_rule(rf"\b(?:{_DAY_3})(?:(?:\s*(?:/|,|&|and)\s*)+(?:{_DAY_3}))+\b",
      lambda m: " and ".join(_DAYS[day[:2]] for day in re.findall(r"[A-Z][a-z]+", m[0])), 0)
_rule(r"\bM/?W/?F\b", "Mondays and Wednesdays and Fridays", 0)
_rule(r"\bT/?Th?/?S(?:at?)?\b", "Tuesdays and Thursdays and Saturdays", 0)
_rule(r"\bq\s?day\b", "every day")
_rule(r"\bq\s+(?=(?:mon|tues|wednes|thurs|fri|satur|sun)day\b)", "every ")
_rule(rf"\bq\s+({_DAY_3})", lambda m: f"every {_DAYS[m[1][:2]][:-1]}", 0)
_rule(r"(?<=day )AM\b", "morning", 0)
_rule(r"\bq\s?(?:week|wk)\b", "every week")
_rule(r"\bq\s?(?:month|mo)\b", "every month")
_rule(r"\bthis\s+am\b", "this morning")
_rule(r"(?<![\d:])(?<!\d )\bAM(?= (?:dose|dosing|insulin|meds?)\b)", "morning", 0)
_rule(r"(?<![\d:])(?<!\d )\bPM(?= (?:dose|dosing|insulin|meds?)\b)", "evening", 0)
_rule(r"(?<=[a-z%])\s*/\s*24\s*h(?:(?:ou)?rs?)?\b", " in 24 hours")
_rule(r"(?<=[a-z%L])/(?:day|d)\b", " per day", 0)
_rule(r"(?<=[a-z%])/(?:week|wk)\b", " per week")
_rule(r"(?<=[a-z%])/(?:hour|hr|h)\b", " per hour")
_rule(r"(?<=[a-z%])/(?:minute|min)\b", " per minute")
_rule(r"(?<![\w.])(?P<a>\d+)\s?(?:(?P<min>mins?)|(?P<h>hrs?|h)|(?P<d>d)|(?P<w>wks?)|(?P<mo>mos?))\b",
      lambda m: f"{m['a']} {_period(m)}{'' if m['a'] == '1' else 's'}")

# a plan in steps: "40 mg for 3 days, 30 mg for 3 days", "2 weeks on, 1 week off"
_rule(r"(\bfor \d+ (?:days?|weeks?)),?\s+(?=\d[\d.,]*\s*(?:mg|mcg|units?|tab|tablets?|ml)\b)", r"\1, then ")
_DAYS_OR_WEEKS = r"(\d+)\s*(?:(d|days?)|w|wks?|weeks?)"
_rule(rf"\b(?:for\s+)?{_DAYS_OR_WEEKS}\s+on,?\s*(?:/|and|then)?\s*{_DAYS_OR_WEEKS}\s+off\b",
      lambda m: f"for {m[1]} {'days' if m[2] else 'weeks'}, then none for {m[3]} {'days' if m[4] else 'weeks'}")
# "Follow-up: cardiology 2 wks, PCP 1 wk."
_rule(r"^(?:follow[ -]?ups?|f/u|appts?|appointments?)\b.*", lambda m: re.sub(
    r"(?<!\bin)(?<!\bwithin)(?<!\bafter)(?<!\bevery) (\d+(?: ?(?:-|to) ?\d+)? (?:days?|weeks?|months?))(?=[,;.]|$)", r" in \1", m[0]))
_rule(r"(?:^|(?<=[,;] ))INR(?= (?:check |recheck )?(?:tomorrow|in|on|every|weekly|today|next)\b)", "INR blood test", 0)
_rule(r"\bappts?\b", "appointment")

# words
_rule(r"\btabs\b", "tablets")
_rule(r"\btab\b", "tablet")
_rule(r"\bcaps\b", "capsules")
_rule(r"\b(\d+|m[gc]g?) cap\b(?!\s+of\s+powder)", r"\1 capsule")
_rule(r"\b1st\b", "first")
_rule(r"\b2nd\b", "second")
_rule(r"\b(?:on\s+)?(?:an\s+)?empty\s+stomach\b", "on an empty stomach")
_rule(r"\bL&D\b", "labor and delivery", 0)
# "D/C aspirin" is stop, "D/C home" is go home, and "D/C meds: aspirin" may be either
_rule(r"\bd/c(?=\s+(?!home\b|to\b|on\b|with\b|from\b|med(?:s|icines?|ications?)?\b|instructions?\b|summary\b)[a-z-]+"
      r"(?:\s*(?:[.,;]|$)|\s+(?:and\s+)?(?:start|begin|switch|change)\b))", "stop taking")
_rule(r"\b(drops?|gtts?) ([OA])([DSU])\b", lambda m: f"{m[1]} in {_SIDE[m[3]]} {'eye' if m[2] == 'O' else 'ear'}", 0)
_rule(r"\bAC\s*(?:and|&|\+|/)?\s*HS\b", "before meals and at bedtime", 0)
# "2 L NC" is a flow of oxygen.
_rule(r"(?<=\d)\s*(?:L(?:/min)?|LPM|lpm)\s+(?=(?:(?:via|by|per)\s+)?(?:NC|nasal cannula|O2|oxygen)\b)",
      " liters per minute ", 0)
_rule(r"(?<=per minute )(?:(?:via|by|per)\s+)?(?:NC|nasal cannula)\b", "through the tube in your nose", 0)
_rule(r"\b(?:SpO2|O2 sats?)\b", "oxygen level", 0)
_rule(r"\bO2\b", "oxygen", 0)
_rule(r"\bw/in\b", "within")
_rule(r"\bw/o\b", "without")
_rule(r"(?<!\w)w/\s*", "with ")
_rule(r"\bf/u\b", "follow up")
_rule(r"\bs/p\b", "after")
_rule(r"\bh/o\b", "history of")
_rule(r"\bd/t\b", "due to")
_rule(r"\bb/c\b", "because")
_rule(r"\bs/sx?\b|\bs&s\b", "signs")
_rule(r"\bsx\b", "symptoms")
_rule(r"\bsz\b", "seizure")
_rule(r"\binsulins\b", "insulin")
_rule(r"\btx\b", "treatment")
_rule(r"\bac (?=breakfast|lunch|dinner|meals?\b|food\b)", "before ")
_rule(r"\bi-ii (?=tab|cap|puff|pill|drop)", "1-2 ")
_rule(r"\bextended[- ]release\b", "ER")
_rule(r"\bhob\b", "head of the bed")
_rule(r"\bnte\b|\bnot to exceed\b", "max")
_rule(r"\bx\s?1\b(?!\s*[/\d]|\s*(?:d|days?|w|wks?|weeks?|mo|months?|h|hours?)\b)", "one dose")
_rule(r"\btake\s+(?:two|2)\s+doses\b(?!\s+(?:a|per|each|every)\b)", "double the dose")
_rule(r"\betoh\b", "alcohol")
_rule(r"\bmag ox(?:ide)?\b", "magnesium oxide")
_rule(r"\bpelvic rest\b", "no sex and nothing in the vagina")
_rule(r"^(?:stop|hold|d/c):\s*", "stop taking ")
_rule(r"^(?:start|continue|resume):\s*", "take ")
_rule(r"\b[Aa]bd\b\.?", "abdominal", 0)
_rule(r"\boutpt\b", "outpatient")
_rule(r"\bwts\b", "weights")
_rule(r"\bwt\b", "weight")
_rule(r"\btemp\b(?!\.)", "temperature")
_rule(r"\bmeds\b", "medicines")
_rule(r"\bmed\b", "medicine")
_rule(r"\babx\b", "antibiotics")
_rule(r"\b(\w+)\s*&\s*(\w+)\b", r"\1 and \2")
for _short, _long in _MEDICINES.items():
    _rule(rf"(?<!\w)(?:{_short})" + ("" if _long.endswith(" ") else r"(?!\w)"), _long, 0)
for _short, _long in _CLINICS.items():
    _rule(rf"(?<![\w-])(?:{_short})(?![\w-])", _long, re.I if _short.islower() else 0)
for _short, _long in _CAPITALS.items():
    _rule(rf"(?<!\w)(?:{_short})(?!\w)", _long, 0)


@lru_cache(maxsize=16384)
def written_out(sentence: str) -> str:
    """The same sentence in words. It still begins and ends like one, so that a text splits at the same places."""
    out = sentence
    for pattern, new in _RULES:
        out = pattern.sub(new, out)
    if out == sentence:
        return sentence
    out = re.sub(r"(?<=\S)  +", " ", out).strip()
    if sentence[:1].isupper():
        out = out[:1].upper() + out[1:]
    return out + sentence[-1] if sentence[-1] in ".!?:" and out[-1:] != sentence[-1] else out
