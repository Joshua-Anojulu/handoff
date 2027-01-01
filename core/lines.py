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
from dataclasses import dataclass
from functools import cached_property, lru_cache

from .amounts import NUMBER, SIDES, Amount, amounts_in
from .glossary import ABBREVIATIONS, ABBREVIATIONS_UPPER, OTHER_WORDS, PHRASES, WORDS

# A sentence counts as found when the other text has a place that shares at
# least this share of its words, rare words counting more than common ones.
ENOUGH = 0.5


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
    calls: str = ""                       # the same, if these words ask for it themselves
    order: frozenset[tuple[str, str]] = frozenset()        # before or after what
    lists: tuple[tuple[str, frozenset[str]], ...] = ()     # what a "not" forbids, one by one, if it is a list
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
        if self.calls:
            marks.add(("calls", self.calls))      # "call 911 if it does not help"
        return tuple(sorted(marks, key=repr))


# ---------------------------------------------------------------------------
# words

# Words that mean the same in a hospital and at home. The glossary covers the
# clinical ones; these are the everyday choices a writer makes.
_SAME = """
doctor physician provider clinician prescriber
medicine medication drug pill tablet capsule caplet therapy
help relief relieve
cut incision wound
bandage dressing
stitch suture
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
raise elevate elevated raised prop
walk ambulate walking
soak submerge submersion
leg extremity limb
sit seated sitting
pain ache hurt sore painful
bad severe badly
worse worsen worsening
talk speak speaking talking consult
skip omit miss hold
wash bathe bathing
often frequent frequently
check test recheck retest
insert push stick
finish complete course
stop discontinue quit cessation
limit restrict
salt sodium
drink fluid hydration hydrate
write record log
allow permit let permitted allowed
okay clear cleared
full fully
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
sex sexual intercourse
weight weigh
leave stay remain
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
machine machinery concentrator
refrigerate refrigerator refrigerated fridge
beat rate
milk dairy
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
tomorrow avoid don't doesn't can't won't isn't aren't passing please anything something everything however
three four five six seven eight nine ten twelve
""".split())


def _stem(word: str) -> str:
    for suffix in ("ingly", "ing", "ies", "ed", "es", "ly", "s"):
        if (word.endswith(suffix) and len(word) - len(suffix) >= 3
                and not word.endswith("eed") and not (suffix == "s" and word.endswith("ss"))):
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

_PLAIN = {**{k: v for k, v in PHRASES.items() if v}, **WORDS, **ABBREVIATIONS, **OTHER_WORDS}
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
    text = re.sub(r"\bleave\s+((?:[\w-]+\s+){1,4}?)(?:on|in\s+place|alone)\b", r"do not remove \1", text, flags=re.I)
    text = re.sub(r"\b(?:stays?|remains?)\s+(?:on|in\s+place)(?=\s+(?:until|for)\b|\s*[.,;]|$)", "do not remove", text,
                  flags=re.I)
    # A limit is no ban: "do not take more than 5 doses" is "at most 5 doses".
    text = re.sub(rf"\b(?:(?:do\s+not|don'?t|never)\s+(?:take|give|use|have|drink|eat|exceed)\s+(?:more\s+than\b)?"
                  rf"|(?:no|not)\s+(?:more|greater|higher|longer|heavier)\s+than\b)(?=\s*{NUMBER}\b)", "at most", text, flags=re.I)
    return re.sub(r"\b(?:take|peel|pull)(?:\s+(it|them|(?:the|your)\s+\w+))?\s+(?:off|out)\b",
                  lambda m: f"remove {m[1] or ''}", text, flags=re.I)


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
# what a "not" governs

# "Hold aspirin for 5 days", but not "hold it for pressure" or "hold metoprolol if your pulse is low".
ON_HOLD = (r"hold\s+(?!(?:for|on|onto|still|it|them|off|the\s+dose|this\s+dose|that\s+dose)\b)"
           r"(?![^.;]*\b(?:if|when|for\s+(?:a\s+)?(?:pulse|heart|top|blood|temperature))\b)")
_NOT_RE = re.compile(rf"\b(?:(?P<stop>{ON_HOLD}|stop\s+(?:taking|using))"
                     r"|do\s+not|does\s+not|don'?t|doesn'?t|will\s+not|won'?t|cannot|can'?t|should\s+not|must\s+not|not"
                     r"|no\s+one|nobody|no|none|nothing|hold\s+off(?:\s+on)?|never|avoid"
                     r"|abstain\s+(?:\w+ly\s+)?from|stay\s+away\s+(?:\w+ly\s+)?from|refrain\s+from|without"
                     r"|except(?!\s+(?:for\s+|on\s+)?\d|\s+on\b)|unable\s+to|(?<!\bto\s)prevents?|(?:keeps?|stops?)\s+you\s+from"
                     r"|(?:stay|steer|keep)\s+(?:well\s+)?(?:clear|out)\s+of|give\s+up|leave(?=[^.;]*\balone\b)"
                     r"|keep(?=[^.;]*?\b(?:away\s+from|off|out\s+of)\b))\b",
                     re.I)
# "No driving, swimming, or climbing ladders" forbids all three.
_LISTED = re.compile(r"(?:[^,;:.()]+,\s*)+[^,;:.()]*?\b(?:or|nor)\s+[^,;:.()]+", re.I)
_ORDER = re.compile(r"(?:^|[,;:.])\s*(?:(?:and|so|then|but|you)\s+)*$", re.I)    # not "bruises with no cause, or black stool"
_CLAUSE = re.compile(r"[,;:.()]|\b(?:until|unless|if|when|while|because|but|then|even|and\s+(?:should|must|may|will|can))\b", re.I)


def _scopes(text: str) -> list[tuple[int, int]]:
    """The stretch of text each "not" governs: up to the end of its clause."""
    out = []
    for match in _NOT_RE.finditer(text):
        if match["stop"] and out and match.start() < out[-1][1]:
            continue                    # "do not stop taking it"
        listed = _ORDER.search(text, 0, match.start()) and _LISTED.match(text, match.end())
        end = _CLAUSE.search(text, listed.end() if listed else match.end())
        out.append((match.end(), end.start() if end else len(text)))
    return out


# ---------------------------------------------------------------------------
# reading a text

# A statement starts with what it is about ("The strips will come off"), an
# order starts with a verb or a "no". A statement still counts when it allows
# or demands something, or carries a number.
_STATEMENT = re.compile(r"(?:an?|some|most|many|the|this|these|those|it|they|that|your|you|we|both|there)\b"
                        r"|(?!you\b)\w+\s+(?:can|may|will)\b", re.I)
_REASON = re.compile(r"\w+\s+(?:reduces?|lowers?|increases?|raises?|keeps?|causes?|impairs?|helps?)\b", re.I)
_HAPPENED = re.compile(r"(?!no\b|do\b|avoid\b)(?:[\w-]+\s+){1,6}(?:is|are|was|were|has\s+been|have\s+been)\s+\w+ed\b"
                       r"|.*\b(?:admitted|achieved|grew|showed)\b"
                       r"|(?:diagnosis|procedure|treated|what\s+(?:you\s+have|happened))\b"
                       r"|(?!during\b)[a-z]+ing\s+(?:[\w-]+\s+){0,4}[\w-]+[.:]$"       # "Moving about."
                       r"|.*\sprescribed\.?$", re.I)
_ASKS = re.compile(r"\b(?:should|must|need\s+to|permitted|allowed)\b|\byou\s+(?:may|can)\b", re.I)


def _order(plain: str) -> frozenset[tuple[str, str]]:
    """"After the blood draw": {("after", "blood")}."""
    return frozenset((m[1].lower(), words[0]) for m in re.finditer(r"\b(before|after)\s+([^,;:.()]+)", plain, re.I)
                     if (words := _word_list(m[2])))


def _each_ing(forbidden: list[str]) -> list[str]:
    """"No driving, swimming, or climbing ladders": each of them is forbidden, and not only the first."""
    items = [item for part in forbidden for item in re.split(r",|\bor\b|\bnor\b", part) if re.match(r"\s*\w+ing\b", item)]
    return [words[0] for words in map(_word_list, items) if words]


def _items(sentence: str) -> tuple[tuple[str, frozenset[str]], ...]:
    """"No potassium supplements or salt substitutes" are two things. After "do not" the first one has a verb in it,
    and that may become another one."""
    out = []
    for ban in _BAN.finditer(sentence):
        found = [item.strip() for item in re.split(r",|\bor\b|\band\b|/", _WHY.split(ban[2])[0])]
        if len(found) > 1:
            out += found if ban[1].lower() in ("no", "without", "avoid") else found[1:]
    return tuple((item, words) for item in out if (words := words_in(item)))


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
    read = plain_amounts(sentence, also)
    amounts = amounts_in(read, _scopes(read))
    asks = bool(_ASKS.search(sentence))
    states = (_STATEMENT.match(sentence) or _REASON.match(sentence)) and all(a.unit in SIDES for a in amounts)
    return dict(
        words=frozenset(_word_list(plain)), amounts=amounts,
        drugs=frozenset(name for name, _ in _drug_windows(sentence, also)),
        clinics=tuple((role, _said(FOLLOWUP_ROLES, role, sentence))
                      for role in matching_keys(FOLLOWUP_ROLES, sentence)
                      if role not in ("lab", "imaging")),
        nots=frozenset([words[0] for words in scopes if words] + _each_ing([plain[a:b] for a, b in spans])),
        under=frozenset(word for words in scopes for word in words),
        lists=_items(sentence),
        free=frozenset(_word_list(outside)),
        tells=(asks or not (states or _HAPPENED.match(sentence))) and not sentence.endswith("?"),
        order=_order(plain))


def _stems(*words: str) -> frozenset[str]:
    return frozenset(_CANON.get(_stem(w), _stem(w)) for w in words)


_BAN = re.compile(r"\b(do\s+not|don'?t|avoid|never|no|without)\s+([^.;:()]+)", re.I)
_WHY = re.compile(r"\s(?:as|because|since|so|which|that|while|if|when|until|unless|for|with|during|after|before)\b", re.I)
_ENDING = _stems("skip", "stop", "forget")
_VAGUE = _stems("medicine", "take", "need")       # too common to pin a "not" on


def words_in(text: str) -> frozenset[str]:
    return frozenset(_word_list(_plain(text)))


# "Keep it dry for 48 hours, then remove it" is two instructions, and so is
# "do not smoke, and do not let anybody smoke near the oxygen".
_SECOND = re.compile(r"(?<!\bby)(?<!\buntil)(?<!\bbefore)(?<!\bsince)(?<!\bfrom)(?:,|;)?\s+(?=(?:and\s+)?then\b)|;\s+"
                     r"|,\s+(?=and\s+(?:do\s+)?not\b|but\s+call\b)|\s+(?=and\s+(?:should|must)\s+not\b)", re.I)


def parts_of(sentence: str) -> list[str]:
    return [part for part in _SECOND.split(sentence) if re.search(r"[A-Za-z]", part)]


def read_lines(text: str, also: tuple[str, ...] = ()) -> list[Line]:
    from .extract import _BULLET, _action, carried_actions, segments_with_lines
    rows = text.splitlines()
    whole = segments_with_lines(text)
    actions = carried_actions([sentence for _, sentence in whole])
    parts = [(row, sentence, part, action)
             for (row, sentence), (action, _) in zip(whole, actions)
             if not rows[row].lstrip().startswith("#")
             for part in parts_of(sentence)]
    out, about, about_row = [], "", -1
    for i, (row, sentence, part, action) in enumerate(parts):
        seen = _read(part, also)
        if seen["drugs"]:
            about, about_row = min(seen["drugs"]), row
        near = [j for j, other in enumerate(parts)
                if j != i and other[0] == row and (abs(j - i) == 1 or other[1] == sentence)]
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
                        heading=heading, action=action, calls=_action(part), near=tuple(near),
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
        return all(any(a.agrees(b) for b in self.amounts) or self._adds_up(a) for a in amounts)

    def _adds_up(self, total: Amount) -> bool:
        """"Two tablets, 20 mg each, 40 mg in all" is what "20 mg tabs, 2 tabs" says, and "18 mcg" what "18 mcg caps,
        1 cap" says."""
        if total.unit == "tablets" and total.value == 1:
            units = {a.unit for a in self.amounts}
            return "tablets" not in units and bool(units & {"mg", "units", "mEq"})
        return total.unit in ("mg", "units") and any(
            abs(count.value * each.value - total.value) < 1e-6
            for count in self.amounts if count.unit == "tablets"
            for each in self.amounts if each.unit == total.unit)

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
            # "With meals, hold if not eating" says "eating" both ways, so meeting it without a "not" means nothing.
            out = sorted((said & self.line.free) - line.free - _VAGUE)[:1]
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
            if len(both) <= 2 and len(place.line.marks) > 3 * len(both) and not sure \
                    and not (_BAN.match(line.text) and len(line.under) > 1 and line.under <= place.line.under):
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
