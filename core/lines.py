"""The second reading: line by line, without knowing what a line means.

`core/extract.py` understands four kinds of instruction and has no place for
the others. "Weigh yourself each morning" is not a medicine, an appointment, a
warning sign or a ban, so dropping it used to go unnoticed. It also knows only
the wordings in its tables, so a faithful rewrite in other words looked like a
loss.

This module understands nothing and looks at every sentence. For each one it
finds the place in the other text that shares most of its words, once clinical
words and their plain counterparts count as the same, and asks what has to
survive any rewording:

  amounts   is every number there, with its unit and its "over" or "under"?
  names     is every medicine and every clinic still named?
  nots      is what was forbidden still forbidden?

Both texts go through the same code, as they do in `extract.py`.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from functools import cached_property, lru_cache

from .glossary import ABBREVIATIONS, ABBREVIATIONS_UPPER, PHRASES, WORDS

# A sentence counts as found when the other text has a place that shares at
# least this share of its words, rare words counting more than common ones.
ENOUGH = 0.5


@dataclass(frozen=True)
class Amount:
    value: float
    unit: str
    side: str = ""            # ">" over, "<" under, "" neither
    said: str = field(default="", compare=False)      # as the text has it

    def agrees(self, other: "Amount") -> bool:
        return (abs(self.value - other.value) < 1e-6 and self.unit == other.unit
                and (not self.side or not other.side or self.side == other.side))

    @property
    def daily(self) -> bool:
        return self.value == 1 and self.unit == "per day"

    def __str__(self) -> str:
        return self.said or f"{self.value:g} {self.unit}"


@dataclass(frozen=True)
class Line:
    """One instruction and what must survive a rewrite of it."""
    text: str
    sentence: str = ""                    # the whole sentence, if this is a part
    words: frozenset[str] = frozenset()
    amounts: tuple[Amount, ...] = ()
    drugs: frozenset[str] = frozenset()
    clinics: tuple[tuple[str, str], ...] = ()    # (which, in these words)
    nots: frozenset[str] = frozenset()    # the first word each "not" governs
    under: frozenset[str] = frozenset()   # every word under a "not"
    free: frozenset[str] = frozenset()    # every word that is not
    tells: bool = True                    # tells the patient something to do
    heading: bool = False
    action: str = ""                      # what a warning sign here asks for
    about: str = ""                       # the medicine this line is about
    near: tuple[int, ...] = ()            # sentences it may have been split into
    facts: frozenset[tuple] = frozenset() # what the first reading made of it

    @cached_property
    def marks(self) -> tuple[tuple, ...]:
        """What the sentence is recognised by: words, numbers, its medicine.
        In a fixed order, so that sums of weights never depend on hashing."""
        marks = {("word", word) for word in self.words}
        marks |= {("amount", a.value, a.unit) for a in self.amounts}
        marks |= {(kind, name) for name in self.drugs for kind in ("drug", "about")}
        marks |= {("fact", key) for key in self.facts}
        if self.about and not self.drugs:
            marks.add(("about", self.about))      # "do not exceed 6 tablets"
        return tuple(sorted(marks, key=repr))


# ---------------------------------------------------------------------------
# words

# Words that mean the same in a hospital and at home. The glossary covers the
# clinical ones; these are the everyday choices a writer makes.
_SAME = """
doctor physician provider clinician prescriber
medicine medication drug pill tablet therapy
cut incision wound
bandage dressing
belly abdomen abdominal tummy
poop stool bowel
pee urine urinate urinating urinary void bladder
vomit throw emesis
red redness redder erythema
hard induration rigid rigidity firm strenuous hardness
pus purulent
breath breathe breathing breathless dyspnea
faint fainting syncope
sleep sleepy somnolence drowsy lethargy asleep
wake woken awake rouse rousing
confuse confusion disoriented disorientation
heart cardiac
lung pulmonary
kidney renal
breastbone sternal sternum
nose nasal nostril
mouth oral orally
tube cannula
clot embolism
raise elevate elevated raised
walk ambulate walking
soak submerge submersion
leg extremity limb
sit seated sitting
pain ache hurt sore painful
bad severe badly
worse worsen worsening
talk speak speaking talking
skip omit miss
often frequent frequently
finish complete course
stop discontinue quit cessation
limit restrict
salt sodium
drink fluid hydration hydrate
write record log
allow permit let permitted allowed
okay clear cleared
comfortable tolerate tolerated comfortably
usual normal regular
big large
small minor
shot injection inject
eat food meal diet eating
same consistent steady
two double twice
mucus sputum phlegm
rehab rehabilitation
program programme
call contact phone telephone notify
see visit appointment follow
surgery surgical surgeon operation
begin start
sugar glucose
sex sexual
color colour
tobacco smoke smoking cigarette nicotine
exercise sport sports
number value
upset dyspepsia
further another
low lower decrease decreased less taper
look appearance
slow slowly gradual gradually graded
rest easy
return back resume
protect precaution precautions
peel pull
machine concentrator
office service clinic team department
crackling crepitus
"""

# Too common to say what a sentence is about.
_STOP = frozenset("""
a an the and or to of in on at for with by from as is are be been was were am it
its this that these those you your yours yourself we our us they their them he
she his her do does did not no nor if when while until unless than then so such
any all both each every some other another own can could may might must should
shall will would have has had having get gets got there here up down out off
over under about after before into onto through during because also just only
very too even still again once more most much many lot how what which who whom
whose per via include includes including develop develops experience feel feels
feeling give gives use using used put puts keep keeps kept make makes continue
right away immediately now new one go goes going time times maintain contain
containing amount amounts intake increasing despite long pass day days week weeks
hour hours month months minute minutes daily weekly hourly mg mcg meq ml g f c
gram grams liter liters litre litres pound pounds unit units puff puffs next
tomorrow avoid
""".split())


def _stem(word: str) -> str:
    for suffix in ("ingly", "ing", "ies", "ed", "es", "ly", "s"):
        if (word.endswith(suffix) and len(word) - len(suffix) >= 3
                and not word.endswith("eed")):
            word = word[:-len(suffix)]
            break
    if len(word) > 4 and word[-1] == word[-2] and word[-1] not in "aeiouls":
        word = word[:-1]
    return word[:-1] if len(word) > 3 and word[-1] in "ey" else word


_CANON = {}
for _row in _SAME.strip().splitlines():
    _group = _row.split()
    for _word in _group:
        _CANON.setdefault(_stem(_word), _stem(_group[0]))

_PLAIN = {**{k: v for k, v in PHRASES.items() if v}, **WORDS, **ABBREVIATIONS}
_PLAIN_RE = re.compile(r"(?<![A-Za-z0-9])("
                       + "|".join(re.escape(k) for k in sorted(_PLAIN, key=len, reverse=True))
                       + r")(?![A-Za-z0-9])", re.I)
_UPPER_RE = re.compile(r"\b(" + "|".join(sorted(ABBREVIATIONS_UPPER, key=len, reverse=True))
                       + r")\b")


def _plain(text: str) -> str:
    """Clinical words replaced by the glossary's plain ones."""
    text = _UPPER_RE.sub(lambda m: ABBREVIATIONS_UPPER[m.group()], text)
    text = _PLAIN_RE.sub(lambda m: _PLAIN[m.group().lower()], text)
    text = re.sub(r"\b(\w+)[\s-]free\b(?!\s+of\b)", r"no \1", text)   # "symptom free"
    text = re.sub(r"\bfree\s+of\s+(\w+)", r"no \1", text)            # "free of fever"
    return re.sub(r"\b(?:take|peel|pull)\s+(it|them|the\s+\w+)\s+off\b", r"remove \1",
                  text, flags=re.I)


def _word_list(plain: str) -> list[str]:
    """The telling words of a text that has been through `_plain`."""
    out = []
    for token in re.findall(r"[a-z][a-z\-']*", plain.lower()):
        if token in _STOP or len(token) < 2:
            continue
        stem = _stem(token)
        out.append(_CANON.get(stem, stem))
    return out


# ---------------------------------------------------------------------------
# amounts

_COUNT = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
          "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12,
          "once": 1, "twice": 2}
_N = r"(?:\d+(?:,\d{3})*(?:\.\d+)?|" + "|".join(_COUNT) + r")"

# (pattern after the number, canonical unit, factor). Hours that make whole
# days, weeks and months are counted in days, so "72 hours" is "3 days".
_UNITS = (
    (r"mg/dl", "mg/dL", 1), (r"mmol/l", "mmol/L", 1),
    (r"mcg|micrograms?", "mcg", 1), (r"mg|milligrams?", "mg", 1),
    (r"meq", "mEq", 1), (r"g|grams?", "mg", 1000),
    (r"ml|millilit(?:er|re)s?", "mL", 1), (r"lit(?:er|re)s?", "litres", 1),
    (r"units?", "units", 1), (r"puffs?", "puffs", 1),
    (r"tablets?|pills?|capsules?", "tablets", 1), (r"cups?", "cups", 1),
    (r"pounds?|lbs?", "pounds", 1), (r"kilograms?|kgs?", "kilograms", 1),
    (r"(?:°\s*|degrees\s+)?f|fahrenheit", "F", 1),
    (r"(?:°\s*|degrees\s+)?c|celsius", "C", 1), (r"pads?", "pads", 1), (r"%|percent", "%", 1),
    (r"min(?:ute)?s?", "minutes", 1), (r"h(?:ou)?rs?|h", "hours", 1),
    (r"(?:more\s+)?days?", "days", 1), (r"weeks?", "days", 7),
    (r"months?", "days", 30), (r"years?", "days", 365),
)
_PERIOD = {"minute": "minute", "hour": "hour", "hourly": "hour", "day": "day",
           "daily": "day", "morning": "day", "night": "day", "nightly": "day",
           "evening": "day", "week": "week", "weekly": "week", "month": "month"}
_SHORT = {"QD": (1, "per day"), "BID": (2, "per day"), "TID": (3, "per day"),
          "QID": (4, "per day"), "QHS": (1, "per day")}
_EACH = r"(?:an?|per|each|every|in\s+(?:an?|one|any)|the\s+next)"

_AMOUNT_RE = re.compile(
    r"(?P<short>\b(?:QD|BID|TID|QID|QHS)\b)"
    rf"|(?:\bq|\bevery\s+)(?P<gap>{_N})(?:\s*(?:-|to)\s*(?P<gap2>{_N}))?\s*(?P<gapunit>h(?:ours?)?|days?|weeks?)\b"
    rf"|\b(?P<times>{_N})(?:\s+times)?\s+(?:{_EACH}\s+(?P<per>minute|hour|day|morning|night|evening|week|month)|(?P<ly>daily|weekly|hourly))\b"
    rf"|\bin\s+(?:any\s+)?(?P<full>24\s+hours)\b"
    rf"|(?P<edge>(?<![\d.])(?<![A-Za-z]){_N})\s*(?P<unit>"
    + "|".join(pattern for pattern, _, _ in _UNITS) + r")(?![A-Za-z])"
    rf"|\b{_EACH}\s+(?P<each>minute|hour|day|morning|night|evening|week|month)\b"
    r"|\b(?P<plain>daily|weekly|hourly|nightly)\b|(?P<bed>\bat\s+bedtime\b)"
    r"|\b(?:next\s+(?P<next>week|month)|(?P<soon>tomorrow))\b", re.I)

_OVER = r"over|above|(?:more|greater|higher|longer|bigger|larger)\s+than|exceeds?|at\s+least|minimum(?:\s+of)?|after"
_UNDER = (r"under|below|(?:less|fewer|lower)\s+than|falls?\s+below|at\s+most|up\s+to|maximum(?:\s+of)?"
          r"|limit(?:\s+\w+){0,2}\s+to|restrict(?:\s+\w+){0,3}\s+to|within|before")
_SIDE_RE = re.compile(rf"(?:\b(?P<over>{_OVER})|\b(?P<under>{_UNDER}))\s+$", re.I)
_NOT_RE = re.compile(r"\b(?:do\s+not|does\s+not|don'?t|doesn'?t|will\s+not|won'?t|cannot|can'?t"
                     r"|should\s+not|must\s+not|not|no|never|avoid|abstain\s+from|stay\s+away\s+from"
                     r"|refrain\s+from|without|unable\s+to|prevents?|(?:keeps?|stops?)\s+you\s+from"
                     r"|(?:stay|steer|keep)\s+(?:well\s+)?(?:clear|out)\s+of|give\s+up|leave(?=[^.;]*\balone\b)"
                     r"|keep(?=[^.;]*\baway\s+from\b))\b",
                     re.I)
_CLAUSE = re.compile(r"[,;:.()]|\b(?:until|unless|if|when|while|because|but|then|even)\b", re.I)


def _number(token: str) -> float:
    token = token.lower().replace(",", "")
    return float(_COUNT[token]) if token in _COUNT else float(token)


def _scopes(text: str) -> list[tuple[int, int]]:
    """The stretch of text each "not" governs: up to the end of its clause."""
    out = []
    for match in _NOT_RE.finditer(text):
        end = _CLAUSE.search(text, match.end())
        out.append((match.end(), end.start() if end else len(text)))
    return out


def _amounts(text: str) -> tuple[Amount, ...]:
    scopes, out = _scopes(text), []
    for m in _AMOUNT_RE.finditer(text):
        g = m.groupdict()
        if g["short"]:
            value, unit = _SHORT[g["short"].upper()]
        elif g["gap"]:
            word = "days" if g["gapunit"].lower().startswith("d") else (
                "weeks" if g["gapunit"].lower().startswith("w") else "hours")
            value, unit = _number(g["gap2"] or g["gap"]), f"{word} apart"
            if g["gap2"]:
                out.append(Amount(_number(g["gap"]), unit, said=m.group()))
        elif g["times"]:
            value, unit = _number(g["times"]), "per " + _PERIOD[(g["per"] or g["ly"]).lower()]
        elif g["next"] or g["soon"]:
            value, unit = {"week": 7.0, "month": 30.0}.get((g["next"] or "").lower(), 1.0), "days"
        elif g["full"] or g["bed"]:
            value, unit = 1.0, "per day"
        elif g["each"] or g["plain"]:
            value, unit = 1.0, "per " + _PERIOD[(g["each"] or g["plain"]).lower()]
        else:
            value = _number(g["edge"])
            unit, factor = next((name, by) for pattern, name, by in _UNITS
                                if re.fullmatch(pattern, g["unit"], re.I))
            value *= factor
            if unit == "hours" and value % 24 == 0:
                value, unit = value / 24, "days"
        side = _SIDE_RE.search(text[:m.start()])
        said = text[side.start() if side else m.start():m.end()].strip()
        sign = "" if not side else ">" if side.group("over") else "<"
        if sign and any(a <= side.start() < b or a <= m.start() <= b and side.start() <= a
                        for a, b in scopes):
            sign = "<" if sign == ">" else ">"      # "not more than" is "at most"
        out.append(Amount(float(value), unit, sign, said))
    return tuple(dict.fromkeys(out))


# ---------------------------------------------------------------------------
# reading a text

# A statement starts with what it is about ("The strips will come off"), an
# order starts with a verb or a "no". A statement still counts when it allows
# or demands something, or carries a number.
_STATEMENT = re.compile(r"(?:an?|the|this|these|those|it|they|that|your|you|we|both|there)\b"
                        r"|(?!you\b)\w+\s+(?:can|may|will)\b", re.I)
_REASON = re.compile(r"\w+\s+(?:reduces?|lowers?|increases?|raises?|keeps?|causes?|impairs?|helps?)\b", re.I)
_HAPPENED = re.compile(r"(?!no\b|do\b|avoid\b)(?:[\w-]+\s+){1,6}(?:is|are|was|were|has\s+been|have\s+been)\s+\w+ed\b"
                       r"|.*\b(?:admitted|achieved|grew|showed)\b"
                       r"|(?:diagnosis|procedure|treated|what\s+(?:you\s+have|happened))\b"
                       r"|.*\sprescribed\.?$", re.I)
_ASKS = re.compile(r"\b(?:should|must|need\s+to|permitted|allowed)\b|\byou\s+(?:may|can)\b", re.I)


@lru_cache(maxsize=16384)
def _read(sentence: str, also: tuple[str, ...] = ()) -> dict:
    from .extract import _drug_windows, _said, plain_amounts         # the shared vocabulary
    from .vocab import FOLLOWUP_ROLES, matching_keys
    # The glossary first, or "intractable" would gain a "not" when it becomes
    # "that will not stop".
    plain = _plain(sentence)
    spans = _scopes(plain)
    scopes = [_word_list(plain[a:b]) for a, b in spans]
    outside = plain
    for a, b in reversed(spans):
        outside = outside[:a] + " " + outside[b:]
    amounts = _amounts(plain_amounts(sentence, also))
    asks = bool(_ASKS.search(sentence))
    states = (_STATEMENT.match(sentence) or _REASON.match(sentence)) and not amounts
    return dict(
        words=frozenset(_word_list(plain)), amounts=amounts,
        drugs=frozenset(name for name, _ in _drug_windows(sentence, also)),
        clinics=tuple((role, _said(FOLLOWUP_ROLES, role, sentence))
                      for role in matching_keys(FOLLOWUP_ROLES, sentence)
                      if role not in ("lab", "imaging")),
        nots=frozenset(words[0] for words in scopes if words),
        under=frozenset(word for words in scopes for word in words),
        free=frozenset(_word_list(outside)),
        tells=asks or not (states or _HAPPENED.match(sentence)))


def _stems(*words: str) -> frozenset[str]:
    return frozenset(_CANON.get(_stem(w), _stem(w)) for w in words)


_ENDING = _stems("skip", "stop", "forget")
_VAGUE = _stems("medicine", "take", "need")       # too common to pin a "not" on


def words_in(text: str) -> frozenset[str]:
    return frozenset(_word_list(_plain(text)))


def amounts_in(text: str) -> tuple[Amount, ...]:
    return _amounts(text)


# "Keep it dry for 48 hours, then remove it" is two instructions, and so is
# "do not smoke, and do not let anybody smoke near the oxygen".
_SECOND = re.compile(r"(?:,|;)?\s+(?=(?:and\s+)?then\b)|;\s+|,\s+(?=and\s+(?:do\s+)?not\b)", re.I)


def read_lines(text: str, also: tuple[str, ...] = ()) -> list[Line]:
    from .extract import _BULLET, _action, carried_actions, segments_with_lines
    rows = text.splitlines()
    whole = segments_with_lines(text)
    actions = carried_actions([sentence for _, sentence in whole])
    parts = [(row, sentence, part, action)
             for (row, sentence), (action, _) in zip(whole, actions)
             if not rows[row].lstrip().startswith("#")
             for part in _SECOND.split(sentence) if re.search(r"[A-Za-z]", part)]
    out, about, about_row = [], "", -1
    for i, (row, sentence, part, action) in enumerate(parts):
        seen = _read(part, also)
        if seen["drugs"]:
            about, about_row = min(seen["drugs"]), row
        near = [j for j in (i - 1, i + 1) if 0 <= j < len(parts) and parts[j][0] == row]
        if part.endswith(":"):
            # A heading and the list under it are one instruction.
            for j in range(i + 1, len(parts)):
                if any(not rows[k].strip() for k in range(row, parts[j][0])):
                    break
                near.append(j)
        # "MEDICATIONS" asks for nothing. "Call 911 for:" and "FOR 8 WEEKS" do.
        bullet = bool(_BULLET.match(rows[row]))
        heading = (part == sentence and not bullet and not seen["amounts"]
                   and (part[-1] not in ".!?:" or part[-1] == ":" and not action))
        # A sign under "Call 911 for:" asks for a call, whatever its grammar.
        asks = bool(_action(sentence)) or bool(action) and bullet
        out.append(Line(part, sentence, **{
            **seen, "tells": not heading and (asks or seen["tells"] and _read(sentence, also)["tells"])},
                        heading=heading, action=action, near=tuple(near),
                        about=about if about_row == row else ""))
    return out


# ---------------------------------------------------------------------------
# comparing two texts

@dataclass(frozen=True)
class Place:
    """A sentence of the other text, together with the ones it may be split over."""
    line: Line | None = None
    words: frozenset[str] = frozenset()
    amounts: tuple[Amount, ...] = ()
    drugs: frozenset[str] = frozenset()
    clinics: frozenset[str] = frozenset()
    marks: frozenset[tuple] = frozenset()
    group: tuple[Line, ...] = ()

    def names(self, drug: str) -> bool:
        """"Insulin" is named where insulin glargine is."""
        return any(name == drug or name.startswith(drug + " ") for name in self.drugs)

    def has(self, amounts) -> bool:
        return all(any(a.agrees(b) for b in self.amounts) for a in amounts)

    def allows(self, line: Line, around: frozenset[str], same_word: bool = False) -> list[str]:
        """What `line` forbids and this place does not. `around` are the words
        said without a "not" next to `line` itself."""
        only = line.nots - line.free - around - _VAGUE
        out = sorted(word for word in only
                     if any(g.tells and word in g.free - g.under for g in self.group))
        # In other words, and with no "not" at all: "put powder on the cut" for
        # "do not apply powder to the incision". Where the "not" is about
        # stopping only that word counts, because "do not skip a dose" and "take
        # every dose" are the same.
        if not out and not same_word and not self.line.nots:
            said = line.nots if line.nots & _ENDING else line.under
            out = sorted((said & self.line.free) - _VAGUE)[:1]
        return out


class Finder:
    """Finds, for a sentence of one text, its place in the other."""

    def __init__(self, own: list[Line], other: list[Line]) -> None:
        self.count = Counter(mark for line in own for mark in line.marks)
        self.around = {line.text: frozenset().union(*(own[j].free for j in line.near))
                       for line in own}
        self.found: dict[str, Place] = {}
        self.places: list[Place] = []
        self.at: dict[str, Place] = {}                # the place of a line itself
        self.having: dict[tuple, list[int]] = {}      # which places have a mark
        for line in other:
            if line.heading:
                continue      # "SLEEP" over a paragraph does not say how to sleep
            group = (line, *(other[j] for j in line.near))
            marks = frozenset(mark for g in group for mark in g.marks)
            self.places.append(Place(
                line, frozenset().union(*(g.words for g in group)),
                tuple(a for g in group for a in g.amounts),
                frozenset().union(*(g.drugs for g in group)),
                frozenset(which for g in group for which, _ in g.clinics),
                marks, group))
            self.at.setdefault(line.text, self.places[-1])
            for mark in marks:
                self.having.setdefault(mark, []).append(len(self.places) - 1)

    def find(self, line: Line) -> Place:
        """The place that shares the most of what this sentence is recognised
        by. The rarer a word is in its own text, the more it says."""
        if line.text not in self.found:
            self.found[line.text] = self._find(line)
        return self.found[line.text]

    def _find(self, line: Line) -> Place:
        weight = {mark: (0.5 if mark[0] == "about" else 1) / max(self.count[mark], 1)
                  for mark in line.marks}
        # A fact both readings know is a bonus. One the first reading missed
        # over there is no reason to doubt the line.
        enough = ENOUGH * sum(w for mark, w in weight.items() if mark[0] != "fact")
        shared: dict[int, float] = {}
        for mark, w in weight.items():
            for i in self.having.get(mark, ()):
                shared[i] = shared.get(i, 0.0) + w
        best, rank = Place(), None
        for i in sorted(shared):
            place = self.places[i]
            if shared[i] < enough - 1e-9:
                continue
            both = [mark for mark in line.marks if mark in place.line.marks]
            sure = {kind for kind, *_ in both} & {"amount", "fact", "drug"} or (
                ("about", line.about) in both and (len(both) > 1 or not line.words - _VAGUE))
            if len(both) <= 2 and len(place.line.marks) > 3 * len(both) and not sure:
                continue      # "Use your legs" is not any line with a leg in it
            if not line.nots and line.words and line.words <= place.line.under:
                continue      # "then remove it" is not "do not remove it"
            context = len(self.around[line.text] & place.words) / (len(place.words) or 1)
            here = (round(shared[i] + sum(weight[mark] for mark in both) + context
                          + (bool(line.nots) == bool(place.line.nots)) / 2
                          + (line.about == place.line.about) / 2, 9),
                    -len(place.marks))
            if rank is None or here > rank:
                best, rank = place, here
        return best
