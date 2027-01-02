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


# A day in figures is month first in one country and day first in another, and "5/7" in the second is also 5 days. These
# are written in the second one only.
_ABROAD = False          # the line that is being read has one of these in another sentence
_BRITISH = re.compile(r"\b(?:BD|TDS|QDS|BNO|GP|TTO|A&E|DSN|BMs|nocte|mane|s/c|sachets?|\d+/52|(?:7|14|21|28)/7|999|TED|[Pp]aracetamol|[Ss]albutamol"
                      r"|[Cc]o-[a-z]+|Clexane|Movicol|Calpol|Fluclox)\b")


def _british(sentence: str) -> bool:
    return _ABROAD or _BRITISH.search(sentence) is not None


def _date(m: re.Match) -> str:
    """"Resume 1/12" is January 12. In "until 1/12 BD" it is December 1."""
    day, month = (m[2], m[3]) if _british(m.string) else (m[3], m[2])
    share = m[1].lower() == "by" and re.search(r"\b(?:reduc|decreas|increas|cut|lower|taper|rais)", m.string[:m.start()], re.I)
    if share or not (1 <= int(month) <= 12 and 1 <= int(day) <= 31):        # "cut the dose by 1/2"
        return m[0]
    return f"{m[1]} {_MONTHS[int(month) - 1]} {int(day)}"


_TO_SEE = re.compile(r"\b(?:clinic|OPD|GP|review|outpatients?|f/u|r/v|appt|appointment|ortho|surgeon|physio|nurse)\s+$", re.I)


def _sevenths(m: re.Match) -> str:
    """"TDS 5/7" is three times a day for 5 days, "in 1/52" in 1 week. "Labs 3/7" stays, it may be March 7."""
    count, weeks = int(m[2]), m[3] == "52"
    if not m[1] and _TO_SEE.search(m.string[:m.start()]) and (weeks or _british(m.string)):
        return f"in {count} {'week' if weeks else 'day'}{'' if count == 1 else 's'}"
    if not (weeks or m[1] or count > 12 or _british(m.string)):
        return m[0]
    return f"{m[1] or 'for '}{count} {'week' if weeks else 'day'}{'' if count == 1 else 's'}"


# ---------------------------------------------------------------------------
# names and letters. Those that are also a word or a name count in capitals only.

# who to see or call
_CLINICS = {"ortho": "orthopedics", "neuro": "neurology", "onc": "oncology", "pulm": "pulmonology", "cards": "cardiology",
            "endo": "endocrinology", "peds": "pediatrics", "uro": "urology", "nephro": "nephrology", "rheum": "rheumatology",
            "[Ss]urg(?= clinic| follow| f/u)": "surgery", "derm": "dermatology", "heme": "hematology", "GI(?= (?:clinic|to|in|at|will|visit|follow))": "gastroenterology",
            "HF clinic": "heart failure clinic", "MFM": "high-risk pregnancy clinic", "HD": "dialysis"}
_MEDICINES = {
    "MTX": "methotrexate", "[Pp]red(?= taper|nisone| \\d)": "prednisone", "NPH insulin": "NPH",
    "APAP": "acetaminophen", "ASA": "aspirin", "HCTZ": "hydrochlorothiazide", "NTG": "nitroglycerin",
    "FeSO4": "ferrous sulfate", "KCl": "potassium chloride", "CaCO3": "calcium carbonate", "MgOx": "magnesium oxide",
    "[Mm]etop(?:rolol)? succ": "metoprolol succinate", "[Mm]etop(?:rolol)? tart": "metoprolol tartrate", "[Mm]etop": "metoprolol",
    "[Aa]zithro": "azithromycin", "[Aa]torva": "atorvastatin", "[Rr]osuva": "rosuvastatin", "[Cc]lopi": "clopidogrel",
    "[Ss]piro(?= \\d)": "spironolactone", "[Oo]xy(?= \\d)": "oxycodone", "[Dd]oxy(?= \\d)": "doxycycline", "[Aa]mlo(?= \\d)": "amlodipine",
    "[Gg]aba(?= \\d)": "gabapentin", "[Ff]uro(?= \\d)": "furosemide", "[Bb]up[-/]nal(?:oxone)?": "buprenorphine-naloxone", "[Cc]hlorhex": "chlorhexidine", "[Dd]uonebs?": "DuoNeb",
    "TMP[-/]SMX|SMX[-/]TMP": "trimethoprim-sulfamethoxazole", "MVI": "multivitamin",
    r"PEG(?:\s*3350|(?=\s+(?:\d+\s*g\b|powder|packets?|capfuls?)))": "polyethylene glycol", "[Aa]mox(?:icillin)?[-/ ]clav": "amoxicillin-clavulanate",
    "[Pp]olyethylene glycol 3350": "polyethylene glycol", r"[Vv]it\.? (?=[A-K]\b)": "vitamin ",
}
_CAPITALS = {
    "CP": "chest pain", "SOB": "shortness of breath", "HA": "headache", "AMS": "confusion",
    "BMs": "bowel movements", "BM": "bowel movement",
    "UOP": "urine output", "SBP": "top number of your blood pressure", "BP": "blood pressure", "HR": "heart rate",
    "FSBG|FSBS|BG|BS": "blood sugar", "WBAT": "put as much weight on it as is comfortable",
    "UECs?|U&Es?": "kidney blood test", "FBC": "full blood count", "TFTs?": "thyroid blood test",
    "NPO": "nothing by mouth", "(?<=after )MN|(?<=at )MN|(?<=before )MN|(?<=past )MN": "midnight", "NWB": "no weight bearing", "ROM": "range of motion", "DSD": "dry sterile dressing",
    r"(units?|m[gL]) S[CQ]": r"\1 under the skin",
    "Na": "sodium", "TD": "on the skin", "NS": "normal saline", "ABD(?: pad)?": "thick pad", "ATC": "around the clock",
    "RTC": "return to clinic", "RTW": "return to work",
    r"(\d|minutes?|hours?|QD|BID|TID|QID|daily|PO|skin) AC": r"\1 before meals",
    r"(\d|minutes?|hours?|QD|BID|TID|QID|daily|PO|skin) PC": r"\1 after meals",
    "no BLT": "no bending, lifting or twisting", "OOB": "out of bed", "HHA": "home health aide", "SW(?= (?:to|will))": "social worker",
    r"DOL (\d+)": r"\1 days old", "DSN": "diabetes nurse",
    "OJ": "orange juice", "OTA": "open to air", "HS": "bedtime", "RUE": "right arm", "LUE": "left arm", "RLE": "right leg", "LLE": "left leg",
    r"R(?= [a-z]{3,})": "right", r"(?<!\d )(?<!\d)L(?= [a-z]{3,})": "left",
    r"(?<!itamin )(?<!Vit )(?<!vit )K(?= supplement| and Cr\b| level|-rich| \d)": "potassium",
    r"(?<=K and )Cr|(?<=potassium and )Cr": "creatinine", "Pt": "patient", "EGD": "upper endoscopy", "CXR": "chest x-ray",
    r"(BMP|CMP|CBC|LFTs?|TSH)(?! (?:blood )?test)": r"\1 blood test", r"T(?= (?:is )?(?:over|above|at or|below)\b)": "temperature",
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
# "Call the office: temperature over 101", "ER: chest pain", "numb foot: 911"
_rule(r"(?:^|(?<=[.;] ))(?:ED|ER|A&E|RTED)\s*:?\s+(?=(?!(?:for|if|when|with|immediately|now|right|at|to|by|in|or|and|the)\b)[a-z])(?![a-z]+\s+\d+\s*mg)", "go to the emergency room for ", 0)
_rule(r"^((?:call|phone|ring|tell|notify|return|come\s+back)(?:\s+[\w']+){1,4}):\s+(?=\S)", r"\1 for ")
_rule(r":\s*911\b", ": call 911")
_rule(r"\brepeat\s+x\s?1\b", "repeat once")
_rule(r"(\b(?:twice|once|\w+\s+times)\s+(?:a|per)\s+day),?\s+every\s+(?:single\s+)?day\b", r"\1")
_rule(r"\b([\w-]+(?:(?:,\s+(?:and\s+|or\s+)?|\s+(?:and|or)\s+)[\w-]+)*)\s+(?:is|are)\s+off[- ]limits\b", r"avoid \1")
# "If your temperature is 38 or more": that is Celsius
_rule(r"\b(temp(?:erature)?|fever)\b([^.;,\d]{0,30}?)\b(3[5-9]|4[0-2])((?:\.\d)?)(?![\d.]*\d|\s*(?:C\b|F\b|\u00b0|degrees|hours?|days?|weeks?|%|/))", r"\1\2\3\4 C")
# "The cut turns red"
_rule(r"\b(incision|cut|wound)\s+(?:(?:is|gets?|turns?|looks?|becomes?|goes)\s+)?red\b(?!\s+(?:streaks?|lines?))", r"\1 redness")
# "Put ice on it for 20 minutes, then take it off for 40 minutes"
_rule(r"\bon\b((?:\s+(?!for\b)[a-z]+){0,4})\s+for\s+(\d+)\s*(minutes?|hours?)\b([^.;\d]{0,30}?)\boff\b([^.;\d]{0,12}?)\bfor\s+(\d+)\s*(minutes?|hours?)\b", r"on\1, \2 \3 on, \6 \7 off")
_rule(r"\brefills?\s*:?\s*0\b", "no refills")
# "Stop enoxaparin once the INR is above 2"
_rule(r"\b(?:stop\s+taking|stop|discontinue)\s+([\w-]+)\s+(?:once|when|as\s+soon\s+as)\s+(?=[^.;]*(?:\b(?:over|above|below|under|than)|[<>])\s*\d)", r"keep taking \1 until ")
# "Shrimp 2/2" is no date: "anaphylaxis secondary to shrimp"
_rule(r"(?<=[a-z] )2/2\s+(?:to\s+)?(?=[a-z]{3,})", "due to ", 0)
_rule(r"(\d/\d)\s+of\s+an?\s+(?=(?:inch|cup|teaspoon|tablespoon|mile)\b)", r"\1 ")
_rule(r"\btest\s+your\s+blood\b(?!\s+(?:sugar|glucose|pressure|clotting))", "do a blood test")
_rule(r"(\b(?:no|not|don'?t|never|avoid)\b[^.;]*?)\buntil\s+(\d+\s+(?:hours?|days?|weeks?)\s+after)\b", r"\1for \2")
_rule(r"\bthen\s+off\b", "then stop")
_rule(r"\bnot\s+to\s+be\s+(re)?(started|taken|used|given|resumed|stopped|removed)\b", lambda m: "do not " + (m[1] or "") + {
    "started": "start", "taken": "take", "used": "use", "given": "give", "resumed": "resume", "stopped": "stop", "removed": "remove"}[m[2].lower()])
_rule(r"\bstart\s+(?:(?:taking|using)\s+)?(it|them|this|(?:the|your)\s+\w+)\s+again\b", r"restart \1")
_rule(r"\bleave\s+(?=\d+\s*(?:min\w*|hours?)\s+between\b)", "wait ")
# "Wait at least 6 hours before you take another one", "leave 4 hours between doses"
_SO_LONG = r"(\d+|two|three|four|six|eight|twelve)\s+hours"
_ANOTHER = r"(?:another|(?:the|your)\s+next|any\s+more|more)(?:\s+(?:one|dose|pill|tablet|capsule))?\b"
_rule(rf"\b(?:(?:you\s+)?(?:have\s+to|must|should|need\s+to)\s+)?(?:wait|leave|allow)\s+(?:at\s+least\s+)?{_SO_LONG}\s+(?:before\s+(?:(?:(?:you|he|she|they|your\s+child)\s+)?"
      rf"(?:tak|us|giv|hav)(?:e|es|ing)\s+)?(?:{_ANOTHER}|(?:it|them)\s+again\b)|between\s+(?:(?:each|the|your|two)\s+){{0,3}}(?:doses?|pills?|tablets?|capsules?)\b)",
      r"you can do this every \1 hours")
_rule(rf"\b(?:do\s+not|don'?t)\s+(?:take|use|give|have)\s+{_ANOTHER}\s+(?:for|until)\s+(?:at\s+least\s+)?{_SO_LONG}\b(?:\s+(?:later|have\s+passed|after\s+that))?",
      r"you can do this every \1 hours")
# "You can take one more 2 hours later", "may repeat once in 2 hours"
_rule(r"\b(?:if\s+(?:you\s+)?(?:still\s+)?need(?:ed)?(?:\s+(?:to|it))?,\s+)?(?:you\s+(?:can|may)\s+)?take\s+(?:(?:one|1)\s+more|a\s+second)(?:\s+(?:one|dose|pill|tablet))?\s+(?:after\s+)?"
      r"(\d+|two|three|four)\s+(hours?|minutes?)\b(?:\s+(?:later|after\s+(?:that|the\s+first)(?:\s+one)?))?", r"repeat once in \1 \2")
# "You can have the next one after 8 hours"
_rule(r"\b(?:have|take|give)\s+(?:the\s+next|another)\s+(?:one|dose|pill|tablet|capsule)\s+(?:after|in)\s+(\d+)\s+hours\b", r"take it every \1 hours")
# "Drink nothing after 8 PM", "take no ibuprofen"
_rule(r"\b((?:eat|drink|take|lift|carry|use|put|insert)(?:\s+(?:or|and)\s+(?:eat|drink))?)\s+nothing\b(?!\s+(?:but|except))", r"do not \1 anything")
_rule(r"\b(eat|drink|take|use|give)\s+no\s+(?!more\b|longer\b|less\b|later\b)(?=[a-z])", r"do not \1 any ")
_rule(r"\bnil\s+(?=by\s+mouth\b|orally\b)", "nothing ")
_rule(r"\bnil\b", "no")
_rule(r"(^|[.;:,]\s+|\band\s+)(?:you\s+(?:are|were)\s+)?(?:advised|told|asked|instructed|warned)\s+not\s+to\b", r"\1do not")
_rule(r"\b(?:nothing\s+(?:changes|has\s+changed|is\s+different)|there\s+(?:is|are)\s+no\s+changes?)\s+(?:with|for|about|to)\s+(?=(?:your|the)\b)", "keep taking ")
_rule(r"\bsmoking\s+cessation\b|\bcease\s+smoking\b", "stop smoking")
_rule(r"\b(\d[\d.,]*\s*(?:g|gm|grams?|mg))\s+(?:low[\s-]+)?(sodium|salt|Na|potassium|protein|phosphorus)\s+diet\b", r"diet with at most \1 of \2 per day")
# "On days 2 to 5" is for 4 days.
_rule(r"(^)?\b(?:on\s+)?days?\s+([2-9])\s*(?:-|\u2013|to|through)\s*(\d\d?)\b(?!\s*(?:days?|weeks?|hours?))",
      lambda m: f"for {'the next ' if m[1] is not None else ''}{int(m[3]) - int(m[2]) + 1} days" if int(m[3]) > int(m[2]) else m[0])
_rule(r"\b(?:repeat|recheck|redo)\s+(?=(?:your\s+|the\s+)?(?:INR|CBC|BMP|CMP|TSH|labs?|bloods?)\b)", "check ")
# "Non-weight bearing left leg"
_rule(r"\b(?:strict(?:ly)?\s+)?(?:non[\s-]*weight[\s-]*bearing|no\s+weight[\s-]*bearing)(?:\s+(?:on|through|status))?,?(?=\s+(?:the\s+|your\s+)?(?:left|right|[LR]|both|operative|affected|surgical|injured)\b)",
      "do not put weight on")
_rule(r"\blift(?:ing)?\s+(?:restrictions?|limit)\s*(?::|of|is|=)?\s*(?=\d+\s*(?:lbs?|pounds?|kgs?|kilograms?)\b)", "do not lift more than ")

# "Calf pain -> ED", "any rash -> call", "40 mg x 3 d -> 30 mg x 3 d -> off"
_ARROW = r"\s*(?:\u2192|\u21d2|[-=]+>)\s*"
_rule(rf"(\b(?:d|days?|wks?|weeks?)){_ARROW}(?:off|stop)\b", r"\1, then stop")
_rule(rf"(\b(?:d|days?|wks?|weeks?)){_ARROW}(?=\d)", r"\1, then ")
# "40 mg -> 30 mg -> 20 mg" goes down step by step, "5 mg -> 10 mg" is a dose that changed.
_MASS = r"(?:mg|mcg|g|mEq|units?)(?![\w/])"
_rule(rf"(?<![\d.])\d[\d,.]*\s*{_MASS}(?:{_ARROW}\d[\d,.]*\s*{_MASS}){{2,}}", lambda m: re.sub(_ARROW, ", then ", m[0]))
_rule(rf"(?<![\d./-])(\d[\d,.]*)\s*({_MASS})?{_ARROW}(?=\d[\d,.]*\s*({_MASS}))", lambda m: f"from {m[1]} {m[2] or m[3]} to ")
_rule(rf"{_ARROW}(?:to\s+)?(?:the\s+)?(?:ED|ER|A&E)\b", ": go to the emergency room", 0)
_rule(rf"{_ARROW}(?=911\b)", ": call ")
_rule(_ARROW, ": ")
# "ED for chest pain", "chest pain: ED", "to ED if short of breath". Not "metformin ER 500 mg".
_rule(r"(?:^|(?<=[:;,] ))(?:ED|ER|A&E)\b(?=\s+(?:for|if|when|with|immediately|now|right\s+away)\b|\s*(?:[.;]|$))", "go to the emergency room", 0)
_rule(r"\b((?i:to|at|in|via|from|the|nearest|local|closest))\s+(?:the\s+)?(?:ED|ER|A&E)\b(?!\s+(?:\d|tab|cap|form|version))",
      lambda m: f"{m[1]}{'' if m[1].lower() in ('the', 'nearest', 'local', 'closest') else ' the'} emergency room", 0)
_rule(r"\bn/v/d\b", "nausea, vomiting or diarrhea")
_rule(r"\bn/v\b", "nausea or vomiting")
_rule(r"\u2191\s*(?=gradually|slowly|to\b|by\b)", "increase ")
_rule(r"\u2193\s*(?=gradually|slowly|to\b|by\b)", "decrease ")
_rule(r"\u2191\s*", "more ")
_rule(r"\u2193\s*", "less ")
_rule(r"(?<=[a-z\d]) \+ (?=[a-z])", " and ")
# Only behind a word that asks for a day, because a fraction and two strengths look the same. "After 3/7" stays as it is,
# March 7 here and 3 days there.
_ASKS_FOR_A_DAY = r"on|until|till|by|resume|restart|start|starting|repeat|through|thru|before|since|due|from"
_rule(rf"\b({_ASKS_FOR_A_DAY}|after(?!\s+\d+/7\b)|clinic|visit|appointment|appt|work|school|RTW|RTC|(?:mon|tues|wednes|thurs|fri|satur|sun)day"
      r"|(?:mon|tues?|wed|thu(?:rs?)?|fri|sat|sun)\.?,?)"
      r"\s+(\d{1,2})/(\d{1,2})(?:/(?:20)?\d\d)?\b(?!\s*(?:/|-|(?:mg|mcg|ml|tsp|tbsp|tab(?:let)?s?|pills?|cap(?:sule|let)?s?|cups?|doses?"
      r"|(?:tea|table)spoons?|patch(?:es)?|puffs?|drops?|inch(?:es)?|strength|glass|bottle|pack(?:et)?|of|an?|the|your|hours?|hrs?"
      r"|days?|shifts?|time)\b))", _date)
# "Pelvic ultrasound 02/11." and "bring it to 05/04 visit": nobody writes a share or a strength with a zero in front.
_rule(r"(?<![\d/.-])()(0[1-9]|1[0-2](?=/\d\d?\s+(?:[AP]M|visit|appt|appointment)\b))/(0?[1-9]|[12]\d|3[01])(?:/(?:20)?\d\d)?(?=\s*(?:[.,;)|]|$)|\s+(?:[AP]M|visit|appt|appointment|at|@|\d\d?:\d\d)(?!\w))",
      lambda m: _date(m).strip(), 0)
_rule(rf"\b((?:{'|'.join(_MONTHS)})\s+\d\d?)\s+([AP])M(?=\s+(?:if|when|unless)\b|\s*(?:[.,;)]|$))", lambda m: f"on the {'morning' if m[2] == 'A' else 'evening'} of {m[1]}", 0)
_rule(rf"(?:(?<!\w)(?:{_ASKS_FOR_A_DAY}|after)\s+\d+/7\b|(\b(?:in|within|for|every|over|x)\s+)?(?<![\d/-])(\d{{1,2}})/(7|52)\b(?!\s*/))",
      lambda m: _sevenths(m) if m[2] else m[0])
_rule(r"\bBD\b", "BID", 0)
# once a day there, the right eye here
_rule(r"(?<!drop )(?<!drops )(?<!gtts )(?<!gtt )\bOD\b", lambda m: "QD" if _british(m.string) else m[0], 0)
_rule(r"\bcheck(ing)?\s+BMs\b", r"check\1 blood sugar", re.I)
_rule(r"\b(\d+)[- ]hourly\b", r"every \1 hours")
# "Half past nine in the morning", "at 4 in the afternoon"
_HOURS = {**{word: n for n, word in enumerate([*_ONES, "ten", "eleven", "twelve"], 1)}, **{str(n): n for n in range(1, 13)}}
_MINUTES = {"5": 5, "five": 5, "10": 10, "ten": 10, "20": 20, "twenty": 20, "25": 25}
_HOUR_OF = rf"(?P<hour>{'|'.join(sorted(_HOURS, key=len, reverse=True))})"
_HALF_OF = r"(?:in\s+the\s+(?P<am>morning)|in\s+the\s+(?P<pm>afternoon|evening)|at\s+(?P<night>night))\b"


def _clock(m: re.Match) -> str:
    g, hour = m.groupdict(), _HOURS[m["hour"].lower()]
    minute = int(g.get("minute") or 0) or (30 if g.get("half") else 15 if g.get("quarter") else _MINUTES.get((g.get("some") or "").lower(), 0))
    if (g.get("way") or "").lower() in ("to", "before"):
        hour, minute = (hour - 2) % 12 + 1, 60 - minute
    half = "AM" if m["am"] or m["night"] and hour in (12, 1, 2, 3, 4) else "PM" if m["pm"] or m["night"] else ""
    return f"{g.get('at') or ''}{hour}{f':{minute:02}' if minute or not half else ''}{' ' + half if half else ''}"


_rule(rf"\b(?:(?P<half>half)\s+past|(?:a\s+)?(?:(?P<quarter>quarter)|(?:(?<=at )|(?<=by )|(?<=til )|(?<=till )|(?<=until )|(?<=before )|(?<=after )|(?<=around )|(?<=about ))(?P<some>5|10|20|25|five|ten|twenty)(?:\s+minutes)?)\s+(?P<way>past|after|to|before))"
      rf"\s+{_HOUR_OF}\b(?:\s+o'?clock)?(?:\s+{_HALF_OF})?(?!\s*(?:mg|ml|hours?|days?|weeks?|times))", _clock)
_rule(rf"(?P<at>\b(?:at|by|until|till|before|after|from|around|about)\s+(?:around\s+|about\s+)?){_HOUR_OF}(?::(?P<minute>[0-5]\d))?(?:\s+o'?clock)?\s+{_HALF_OF}", _clock)
_rule(rf"(?P<at>(?<=[AP]M )(?:to|through)\s+){_HOUR_OF}(?::(?P<minute>[0-5]\d))?(?:\s+o'?clock)?\s+{_HALF_OF}", _clock)


def _from_to(m: re.Match) -> str:
    """"9-11 AM", "from 9 to 11 in the morning", and "11-1 PM", which starts in the morning."""
    if m["and"] and (m["said"] or "").lower() != "between":
        return m[0]                                       # "at 5 and 10 PM"
    first, last = _HOURS[m["first"].lower()], _HOURS[m["last"].lower()]
    half = (m["half"] or "").upper() or ("A" if m["am"] and last != 12 else "P")            # "from 10 to 12 in the morning" ends at noon
    before = half if first % 12 < last % 12 else "P" if half == "A" else "A"
    return f"from {first}{m['m1'] or ''} {before}M to {last}{m['m2'] or ''} {half}M"


_rule(rf"(?<![\d:./-])(?:\b(?P<said>from|between)\s+)?(?P<first>{'|'.join(sorted(_HOURS, key=len, reverse=True))})(?P<m1>:[0-5]\d)?\s*(?:-|\u2013|to|until|(?P<and>and))\s*"
      rf"(?P<last>{'|'.join(sorted(_HOURS, key=len, reverse=True))})(?P<m2>:[0-5]\d)?\s*(?:(?P<half>[ap])\.?m\b|(?(said)in\s+the\s+(?:(?P<am>morning)|afternoon|evening)\b|(?!)))", _from_to)
# "One Tylenol 3 tablet" has codeine in it. "Tylenol 3 tablets" are three of the other ones.
_rule(r"\bTylenol\s+(?:#\s?|No\.?\s*)?([34])\b(?!\s*(?:tablets\b|tabs\b|pills\b|capsules\b|times\b|hours?\b|days?\b|weeks?\b|mg\b|g\b|x\b|to\b|or\b|-|[.,/]\d))",
      lambda m: f"acetaminophen-codeine 300/{'30' if m[1] == '3' else '60'} mg", 0)
# 1600 is 4 PM
_rule(r"\b(Mon|Tues?|Wed|Thu(?:rs?)?|Fri|Sat|Sun)\b\.?(?=\s+(?:[01]\d|2[0-3])[0-5]\d\b)", lambda m: _DAYS[m[1][:2]][:-1], 0)
_rule(r"\b(at|by|until|before|after|from|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\s+([01]\d|2[0-3])([0-5]\d)\b(?!\s*(?:mg|mcg|ml|units?|kcal|cal\w*|steps))", lambda m: (
    f"{m[1]} {(int(m[2]) + 11) % 12 + 1}{'' if m[3] == '00' else ':' + m[3]} {'PM' if int(m[2]) > 11 else 'AM'}"))
_rule(r"(?<=\bSPF )(\d+)\s?\+", r"at or above \1")
_rule(r"\bTDS\b", "TID", 0)
_rule(r"\bQDS\b", "QID", 0)
_rule(r"\bnocte\b", "at bedtime")
_rule(r"\bmane\b", "every morning")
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
_rule(rf"\b(?:the\s+)?(\d{{1,2}})(?:st|nd|rd|th)\s+of\s+({'|'.join(_MONTHS)})\b", r"\2 \1")
_rule(r"\b(\d{1,2}) (Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?"
      r"|Nov(?:ember)?|Dec(?:ember)?)\b", r"\2 \1", 0)
_rule(r"\b(an?|\d+|one|two|three)\s+(?:full|whole|entire|solid)\s+(?=(?:hour|day|week|month|minute)s?\b)", r"\1 ")
_rule(r"\b(for|within|after)\s+an?\s+(?=(?:hour|day|week|month|year)\b)", r"\1 1 ")
_rule(r"\bin\s+(?:an?|one|1)\s+day\s+and\s+(?:an?\s+|one\s+)?night\b", "in 24 hours")
_rule(r"\b(?:in|within)\s+(an?|one|\d+)\s+(hour|day|week)(s?)\s+or\s+less\b", lambda m: f"within {'1' if m[1][0] in 'aAoO' else m[1]} {m[2]}{m[3]}")
_rule(r"(\b(?:return|back|come|go|see|visit|clinic|appointment|work|school|again|check|tests?|tested|seen)\b[^.;,\d]{0,40}?)\bin\s+a\s+(?=(?:week|month)\b)", r"\1in 1 ")
_rule(r"\b(?:no|not)\s+(?:sooner|earlier)\s+than\s+(?=\d)", "at least ")
_rule(r"\btwice\b(?=\s*(?:[.,;)]|$))", "2 times")
# "An hour before your MRI", "a week after surgery"
_NO_PACE = r"(?<!time )(?<!times )(?<!once )(?<!twice )"          # not "three times a day before meals"
_rule(rf"{_NO_PACE}\ban?\s+(hour|minute)(?=\s+(?:before|after|later|earlier|ahead\s+of|from\s+now)\b)", r"1 \1")
_rule(rf"{_NO_PACE}" + "".join(rf"(?<!{thing}{s} )" for thing in ("dose", "pill", "tablet", "capsule", "puff", "drop", "spray", "unit") for s in ("", "s"))
      + r"(?<!mg )(?<!mcg )(?<!mL )\ban?\s+(day|week|month)(?=\s+(?:before|after|later|earlier|ahead\s+of|from\s+now)\b)", r"1 \1")
_rule(r"\b(staples?|stitches|sutures?)\s+x\s?(\d+)\b(?!\s*(?:d|days?|w|wks?|weeks?)\b)", r"\2 \1")
# "Knee brace, L."
_rule(r"\b((?i:knee|ankle|wrist|arm|leg|hip|shoulder|foot|hand|elbow|eye|ear|thumb)\b(?:\s+[a-z]+){0,2}),\s+([LR])\b(?=\s*(?:[.,;]|$))",
      lambda m: f"{'left' if m[2] == 'L' else 'right'} {m[1]}", 0)
_rule(r"\bUS\b(?=\s+(?i:renal|abd|pelvi|kidney|liver|thyroid|legs?\b|neck|breast|RUQ|guided|doppler|scan|of\b))", "ultrasound", 0)
_rule(r"\bPD(?=\s+(?i:RN\b|nurse|at\s+home|fluid|catheter|exchanges?|unit|clinic))", "dialysis", 0)
# "The pens that you have not opened yet"
_rule(r"\b(?:(?:that\s+|which\s+)?(?:you\s+)?ha(?:ve|s)|(?:that\s+|which\s+)?(?:is|are))(?:\s+not|n'?t)\s+(?:been\s+)?(opened|used)\b(?:\s+yet)?", r"un\1")
_rule(r"\bhold\s+((?:it|them|(?:the|your)\s+\w+)\s+)in\s+place\b", r"secure \1")
_rule(r"\binfusion\s+sets?\b", "tubing set")
_rule(r"\bhold\s+(?:for\s+)?(?=(?:SBP|HR|BP|MAP|pulse|heart\s+rate|blood\s+(?:pressure|sugar)|glucose|BG|INR)\s*(?:<|>|below|under|over|above|less|at))", "hold if ")
_rule(r"\bthird\s+trimester\b", "last 3 months")
_rule(r"\btake\s+((?:all\s+(?:of\s+)?)?(?:your|the|this|it|them)\b(?:\s+[\w-]+){0,4}?)\s+with\s+you\b", r"bring \1")
_rule(r"\banticoagulation(?=\s+(?:plan|therapy|instructions?|medications?|medicines?|treatment|regimen|goal)\b)", "blood thinner")
_rule(r"(?<=\bmg )iron\s+(pills?|tablets?)\b", r"ferrous sulfate \1")
_rule(r"^LACTATION:\s+", "Breastfeeding: ", 0)
_rule(r"\buntil\s+((?:the\s+|your\s+)?(?:GI|[a-z]+))\s+clears\b(?:\s+(?:it|you|him|her|them))?(?=\s*(?:[.,;]|$))", lambda m: f"until {'the stomach doctor' if m[1] == 'GI' else m[1]} says it is okay")

# "100 unit/mL (3 mL) pen": that is how much is in the pen
_rule(r"(\d[\d.,]*\s*(?:units?|mg|mcg)\s*/\s*ml)\s*\(\s*\d[\d.]*\s*ml\s*\)", r"\1")
# "10-10" and "8-2" are two strengths in one tablet, because a range goes up
_rule(r"(?<![\d./-])(\d+(?:\.\d+)?)-(\d+(?:\.\d+)?)(?=\s*(?:(?:mg|mcg)\b|(?:tablets?|tabs?|capsules?|caps?|pills?|films?|strips?|SL)\b|,\s*\d+\s*(?:tab|cap|pill)))",
      lambda m: f"{m[1]}/{m[2]}" if float(m[1]) >= float(m[2]) else m[0])
# "Max 4/day"
_rule(r"(\b(?:max(?:imum)?(?:\s+of)?|at\s+most|up\s+to|more\s+than)\s+\d+)\s*/\s*(?:d|day)\b", r"\1 per day")
# "15 mg/kg/dose (160 mg)" is 160 mg: how it was worked out is nothing to follow
_rule(r"\b\d[\d.,]*\s*(?:mg|mcg|units?)/kg(?:/\w+)?\s*\(\s*(\d[\d.,]*\s*[a-z]+)\s*\)", r"\1")
_rule(r"\b(\d[\d.,]*\s*(?:mg|mcg|units?|ml))\s*\(\s*\d[\d.,]*\s*(?:mg|mcg|units?)/kg(?:/\w+)?\s*\)", r"\1")

_rule(r"(?<!\d )(?<!\d)\bmin\.?\s+(?=\d)", "at least ")
_rule(r"\bday\s+(\d+)\s+of\s+life\b", r"\1 days old")
_rule(rf"\b(?:{_DAY_3})(?:(?:\s*(?:/|,|&|\+|and)\s*)+(?:{_DAY_3}))+\b",
      lambda m: " and ".join(_DAYS[day[:2]] for day in re.findall(r"[A-Z][a-z]+", m[0])), 0)
# "Repeat BMP Fri."
_rule(r"\b(Mon|Tues?|Wed|Thu(?:rs?)?|Fri)\b\.?(?=\s*(?:[,.;)]|$|(?:at|AM|PM|morning|night|and|or|for|to|if|with)\b))|(?<=\bon )(Sat|Sun)\b\.?", lambda m: (
    _DAYS[(m[1] or m[2])[:2]][:-1] + ("." if m[0].endswith(".") and m.end() == len(m.string) else "")), 0)
# "1 puff in the morning and 1 puff in the evening"
_rule(r"\b(\d+|one|two|three)\s+(\w+)\b([^.;:]{0,80}?)\s+in\s+the\s+morning\s+and\s+\1\s+(?:\2\s+|(?:tablets|puffs|drops|sprays)\s+)?(?:in\s+the\s+evening|at\s+(?:night|bedtime))\b",
      r"\1 \2\3 twice a day")
# "5 mg: one in the morning and one in the evening"
_rule(r"\b(\d+|one|two|three)\s+in\s+the\s+morning\s+and\s+\1\s+(?:in\s+the\s+evening|at\s+(?:night|bedtime))\b", r"\1 twice a day")
_rule(r"\bexcept\s+(?:for\s+)?(?:on\s+)?((?:mon|tues|wednes|thurs|fri|satur|sun)days?)\b(?!\s+\d)", r"but not on \1")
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
_rule(rf"\b(?:q\.?|every)\s*(?P<a>{_N})\s*(?:(?:-|\u2013|to|or)\s*(?P<b>{_N})\s*)?{_TIME}", _every)
_rule(r"\bq\.?\s?o\.?d\b\.?|\bevery\s+second\s+day\b|\bq\.?\s?other\s+day\b", "every other day")
_rule(r"\b(?:q|every)\s*a\.?m\b\.?|\bq\s?morning\b", "every morning")
_rule(r"\b(?:q|every)\s*p\.?m\b\.?|\bq\s?evening\b", "every evening")
_rule(r"\b(once|twice|\w+[- ]times)-a-(day|week|month)\b", r"\1 a \2")
_WEEKDAY = r"(?:Mon|Tues|Wednes|Thurs|Fri|Satur|Sun)day"
_rule(r"\bMon(?:day)?s?\s*(?:to|through|thru|till|-|\u2013)\s*Fri(?:day)?s?\b", "weekdays")
_rule(rf"(?<!and )(?<!or )(?<!, )(?<!& )\b(?:on\s+)?({_WEEKDAY})s\b(?!\s*(?:,|and\b|&|or\b|/|through\b|to\b|-))", r"every \1")
_rule(r"\bM/?W/?F\b", "Mondays and Wednesdays and Fridays", 0)
_rule(r"\bT/?Th?/?S(?:at?)?\b", "Tuesdays and Thursdays and Saturdays", 0)
_rule(r"\bq\s?day\b", "every day")
_rule(r"\bfrom\s+(week|month)\s+to\s+\1\b", r"every \1")
_rule(r"\s*\bfrom\s+day\s+to\s+day\b", "")
_rule(r"\b(?:at\s+least\s+)?(\d+)\s*(?:hours|hrs?|h)\s+apart\b(?!\s+from\b)", r"every \1 hours")
_rule(r"\b(each|every|per)\s+h\b", r"\1 hour")
_rule(r"\bq\s+(?=(?:mon|tues|wednes|thurs|fri|satur|sun)day\b)", "every ")
_rule(r"(?<=day )AM\b", "morning", 0)
_rule(r"((?:tomorrow|this) )([AP])M\b", lambda m: m[1] + ("morning" if m[2] == "A" else "evening"), 0)
_rule(r"(?<=[a-z] )([AP])M\b(?=\s*(?:[.,;)]|$|and\b|or\b))", lambda m: f"in the {'morning' if m[1] == 'A' else 'evening'}", 0)
_rule(r"\b(?:by\s+day|(?:in|during)\s+the\s+day(?:time)?|during\s+day(?:time)?)\b(?!\s+(?:before|after|of)\b|\s+\d)", "in the daytime")
_rule(r"\bq\s?(?:week|wk)\b", "every week")
_rule(r"\bq\s?(?:month|mo)\b", "every month")
_rule(r"(?<![\d:])(?<!\d )\bAM(?= (?:dose|dosing|insulin|meds?|void|urine|labs?)\b)", "morning", 0)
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
_rule(r"\b(for\s+(?:the\s+first\s+)?\d+\s+(?:days?|weeks?)),?\s+and\s+(\d[\d.,]*\s*(?:mg|mcg|units?)\b[^.;]*?\bfor\s+)the\s+(\d+\s+(?:days?|weeks?))\s+after\s+that\b", r"\1, then \2\3")
_rule(r"^(?:from\s+then\s+on|when\s+(?:that|those|the)\s+(?:\w+\s+){0,2}(?:is|are)\s+(?:over|finished|done)),?\s+(?:(?:it|your\s+dose)\s+(?:is|goes\s+to)\s+)?(?=(?:take\s+|you\s+take\s+)?(?:\d|one\b|two\b|three\b|half\b))", "then ")
_DAYS_OR_WEEKS = r"(\d+)\s*(?:(d|days?)|w|wks?|weeks?)"
_rule(rf"\b(?:for\s+)?{_DAYS_OR_WEEKS}\s+on,?\s*(?:/|and|then)?\s*{_DAYS_OR_WEEKS}\s+off\b",
      lambda m: f"for {m[1]} {'days' if m[2] else 'weeks'}, then none for {m[3]} {'days' if m[4] else 'weeks'}")
_rule(r"(\bfor \d+ (?:days?|weeks?)),\s+(?=(?:BID|TID|QID|QD|QHS|daily|once|twice)\b[^,;.]*\bfor\s+\d)", r"\1, then ")
_rule(r"^(?:next|last|lastly|finally|afterwards?),?\s+(?=(?:take\s+)?(?:\d|one\b|two\b|three\b|once\b|twice\b))", "then ")
# "Stop after 7 days at the latest" is "for 7 days at most".
_rule(r"\bstop\s+(?:(?:it|taking\s+it|using\s+it|the\s+[\w-]+)\s+)?after\s+(\d+\s+(?:days?|weeks?))\s+(?:at\s+(?:the\s+latest|(?:the\s+)?most))", r"for at most \1")
_rule(r"\bmax(?:imum)?\s+(?:of\s+)?(\d+\s+(?:days?|weeks?))\b|\b(?:no|not)\s+(?:longer|more)\s+than\s+(\d+\s+(?:days?|weeks?))\b(?!\s+(?:a|per|in)\b)",
      lambda m: f"for at most {m[1] or m[2]}")
# "the third day after surgery", "just one time"
_ORDINAL = {w: n for n, w in enumerate("first second third fourth fifth sixth seventh eighth ninth tenth".split(), 1)}
_rule(rf"\b(?:the\s+)?({'|'.join(_ORDINAL)})\s+(day|week)\s+(?=after\b)", lambda m: (
    f"{_ORDINAL[m[1].lower()]} {m[2]}{'' if m[1].lower() == 'first' else 's'} "))
_rule(r"(?<!even )\b(?:just|only)\s+(?:one\s+time|once)\b(?!\s+(?:a|per|each|every)\b)|\bone\s+time\s+only\b", "one dose")
# "Follow-up: cardiology 2 wks, PCP 1 wk."
_rule(r"^(?:follow[ -]?ups?|f/u|appts?|appointments?)\b.*", lambda m: re.sub(
    r"(?<!\bin)(?<!\bwithin)(?<!\bafter)(?<!\bevery) (\d+(?: ?(?:-|to) ?\d+)? (?:days?|weeks?|months?))(?=[,;.]|$)", r" in \1", m[0]))
_rule(r"\bPT\s*/\s*INR(?:\s+(?:blood\s+)?(?:test|check|draw))?\b", "INR blood test", 0)
# "Repeat XR in 6 wks" is a picture, "Effexor XR 75 mg" a tablet that works all day.
_rule(r"(?:^|(?<=[,;:] )|(?<=\bw/)|\b((?i:w/|repeat|get|need|have|an?|another|follow-up|new|chest|hip|knee|ankle|foot|hand|wrist"
      r"|shoulder|spine|elbow|for|with|and) ))XR\b(?!\s+(?:\d|tab|cap|form|version))", lambda m: f"{m[1] or ''}x-ray", 0)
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
_rule(r"\br/v\b", "review")
_rule(r"\bRTED\b", "return to the emergency room", 0)
_rule(r"\bPHN\b", "public health nurse", 0)
_rule(r"\bOPD\b", "outpatient clinic", 0)
# "Threw it up", "been sick 3 times"
_rule(r"\b(?:throws?|threw|thrown)\s+(?:it|them|(?:the|your)\s+\w+)\s+(?:back\s+)?up\b", "vomit")
_rule(r"\b(?:been|being)\s+sick\s+(?=more\b|over\b|\d|once\b|twice\b|again\b)", "vomiting ")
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
_rule(r"\b(every\s+\d+(?:\s*(?:-|to)\s*\d+)?\s*(?:min(?:ute)?s?|h(?:ou)?rs?|h))\s*x\s?([2-9])\b(?!\s*[/\d]|\s*(?:d|days?|w|wks?|weeks?|mo|months?|h|hours?|doses?|tab\w*|puffs?)\b)", r"\1, up to \2 doses")
_rule(r"(?<![\d)] )\bx\s?([2-9])\b(?!\s*[/\d]|\s*(?:-|d\b|days?|w\b|wks?|weeks?|mo\b|months?|h\b|hrs?|hours?|doses?|tab\w*|cap\w*|puffs?|min\w*|refills?|more\b|a\b|per\b|daily|weekly))", r"\1 times")
_rule(r"\bmod/lg\b", "moderate or large")
_rule(r"\bone\s+day\s+(?:a|per|each|every)\s+week\b", "once a week")
_rule(r"\bx\s?1\b(?!\s*[/\d]|\s*(?:d|days?|w|wks?|weeks?|mo|months?|h|hours?)\b)", "one dose")
_rule(r"\btake\s+(?:two|2)\s+doses\b(?![^.;]*\bapart\b)(?=\s*(?:[.,;]|$|(?:at\s+(?:once|the\s+same\s+time|one\s+time)|together|to\s+(?:make|catch)"
      r"|if\s+you|the\s+next|instead)\b))", "double the dose")
# "100.4 F or higher", "3 or more"
_rule(r"\b(\d[\d.,/]*(?:\s*(?:\u00b0\s*)?(?:degrees\s+)?(?:[FC]|mg/dL|mmol/L|pounds?|lbs?|kg|hours?|days?|degrees|%)(?![\w/]))?)"
      r"\s+(?:or|and)\s+(?:(?P<up>higher|more|above|greater|over|up|heavier|longer)|lower|less|below|under|fewer|lighter|shorter)\b(?!\s*(?:\d|than\b))",
      lambda m: f"at or {'above' if m['up'] else 'below'} {m[1]}")
_rule(r"\banti-inflammatory\s+(?:painkillers?|pain\s+(?:medicines?|relievers?|pills?)|medicines?|drugs?|medications?|pills?)\b", "anti-inflammatories")
_rule(r"\betoh\b", "alcohol")
_rule(r"\bmag ox(?:ide)?\b", "magnesium oxide")
_rule(r"\bbed\s?rest\b", "stay in bed")
_rule(r"\bone\s+step\s+at\s+a\s+time\b", "step by step")
_rule(r"\b(?:bathroom\s+privileges|BRP)\b", "you may get up to use the bathroom")
_rule(r"\bspray\s+((?:[\w-]+\s+){0,2}?)(once|twice)\b(?!\s+(?:a|per|each|every)\s+day)", lambda m: f"use {m[1]}{'1 spray' if m[2].lower() == 'once' else '2 sprays'}")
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

# "Cards 4 wks", "surgery clinic 2 weeks"
_rule(r"(^|[.;,]\s+)((?:[a-z][\w/-]*\s+){0,2}(?:clinic|cardiology|neurology|oncology|pulmonology|urology|nephrology|orthopedics|dermatology"
      r"|endocrinology|rheumatology|hematology|gastroenterology|pediatrics|PCP|GP|(?:family|primary\s+care)\s+doctor))\s+"
      r"(?=\d+(?:\s*(?:-|\u2013|to)\s*\d+)?\s+(?:days?|weeks?|months?)\b(?!\s+(?:ago|prior|before|after|post)))", r"\1\2 in ")

# One order in two ways
_rule(r"\bfor\s+(?=\d+\s+(?:hours?|days?|weeks?)\s+before\b)", "")                   # "hold it 5 days before surgery"
_rule(r"(\b(?:hold|skip|stop\s+taking|(?:do\s+not|don'?t)\s+(?:take|use|give))\b[^.;,]*?\s)for\s+(?=\d+\s+(?:hours?|days?|weeks?)\s+after\b)", r"\1")
# "Stay at 2,000 mg a day or less"
_rule(r"\b(?:stay\s+at|stick\s+to|keep\s+(?:it\s+)?(?:at|to))\s+(\d[\d,.]*\s*(?:mg|g|mcg|tablets?|pills?|capsules?|doses?))\s+(?:a|per|each)\s+day\s+or\s+(?:less|fewer|under|below)\b", r"do not take more than \1 a day")
_rule(r"(^|[.;,:]\s+|\band\s+)(lift|carry|push|pull)\s+(?:no|not)\s+(?:more|heavier|greater)\s+than\b",
      lambda m: f"{m[1]}do not {m[2].lower()} more than")
_rule(r"(?<!blood )(?<!-)\b(sugar|glucose)s?(?:\s+(?:levels?|readings?))?\s+(?:(?:is|are|goes|drops?|falls?|gets|reads|rises?)\s+)?"
      r"(?=(?:at\s+or\s+)?(?:over|under|below|above|less\s+than|lower\s+than|more\s+than|higher\s+than)\s+\d)", "blood sugar ")
_rule(r"\b(blood\s+sugar)s?(?:\s+(?:levels?|readings?))?\s+(?:is|are|goes|drops?|falls?|gets|reads|rises?)\s+"
      r"(?=(?:at\s+or\s+)?(?:over|under|below|above|less\s+than|lower\s+than|more\s+than|higher\s+than)\s+\d)", r"\1 ")
# "Do not take it if your pulse is below 50" is "hold it if your pulse is below 50".
_rule(r"\b(?:do\s+not|don'?t)\s+(?:take|give|use|inject)\s+((?:(?:your|the|this|that|any)\s+)?[\w-]+(?:\s+(?:dose|insulin|pill|tablet|medicine))?\s+)"
      r"(?=(?:if|when)\s+[^.;]*\d)", r"skip \1")
_rule(r"(\b(?:if|when)\s+[^.;,]*\d[^.;,]*,\s+)(?:do\s+not|don'?t)\s+(?:take|give|use|inject)\b", r"\1skip")


@lru_cache(maxsize=16384)
def written_out(sentence: str, line: str = "") -> str:
    """The same sentence in words. It still begins and ends like one, so that a text splits at the same places. `line` is
    what it stands in, because "reduce to OD" alone doesn't say which country it is from."""
    global _ABROAD
    out, _ABROAD = sentence, bool(_BRITISH.search(line))
    for pattern, new in _RULES:
        out = pattern.sub(new, out)
    if out == sentence:
        return sentence
    out = re.sub(r"(?<=\S)  +", " ", out).strip()
    if sentence[:1].isupper():
        out = out[:1].upper() + out[1:]
    return out + sentence[-1] if sentence[-1] in ".!?:" and out[-1:] != sentence[-1] else out
