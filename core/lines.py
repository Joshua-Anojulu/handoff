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
from dataclasses import dataclass, replace
from functools import cached_property, lru_cache

from .amounts import IF_BOTH_SAY, NUMBER, SIDES, Amount, amounts_in
from .glossary import ABBREVIATIONS, ABBREVIATIONS_UPPER, OTHER_WORDS, PHRASES, WORDS
from .kinds import KINDS, OPPOSITES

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
    leans: tuple[tuple[str, str, str], ...] = ()           # "more", "less", "ice", "heat" and the like
    doctors: frozenset[str] = frozenset() # the last name behind every "Dr."
    tested: frozenset[str] = frozenset()  # medicines whose level in the blood is tested
    facts: frozenset[tuple] = frozenset() # what the first reading made of it

    @cached_property
    def marks(self) -> tuple[tuple, ...]:
        """What the sentence is recognised by: words, numbers, its medicine.
        In a fixed order, so that sums of weights never depend on hashing."""
        marks = {("word", word) for word in self.words}
        marks |= {("amount", a.value, a.unit) for a in self.amounts if a.unit != "which dose"}      # "a second one" for "again"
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
wash bathe bathing bath bathtub tub
often frequent frequently
check test recheck retest
insert push stick
finish complete course
stop discontinue quit cessation
limit restrict
salt sodium
drink fluid hydration hydrate
write record log list diary
allow permit let permitted allowed
okay clear cleared
full fully
comfortable tolerate tolerated comfortably
usual normal regular
big large bigger larger
small minor
shot injection inject vaccination vaccine vaccinate immunization
eat food meal diet eating
same consistent steady
two double twice
mucus sputum phlegm
rehab rehabilitation
treat treated treatment
home household house
collect save
bicycle bike cycling
program programme
call contact phone telephone notify ring
see visit appointment follow
surgery surgical surgeon operation
begin start
sugar glucose
sex sexual intercourse
swim swimming pool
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
return back resume restart recommence
protect precaution precautions
peel pull
machine machinery concentrator
refrigerate refrigerator refrigerated fridge
beat rate
milk dairy
office service clinic team department
crackling crepitus
"""

# "Higher than your heart", "below the level of your bladder"
_LEVEL = re.compile(r"\b(?:(?P<above>above|higher\s+than)|below|lower\s+than)\s+(?:the\s+level\s+of\s+)?(?:(?:your|the|his|her)\s+)?(?:heart|bladder|waist|shoulder|knee|hip)(?:\s+level)?\b", re.I)
_COMPARED = re.compile(r"\b(?:no\s+|not\s+)?(?:more|less|fewer|higher|lower|greater)\s+than\b|\bat\s+or\s+(?:above|below)\b"
                       r"|\b(?:lower|upper|low|high)\s+(?:extremit\w*|legs?|limbs?|back|abdom\w*|belly|lobe|arms?|part|number|risk)\b", re.I)


_LABELLED = re.compile(r"\b((?i:tower|building|wing|gate|pod|entrance|door|desk|section))\s+([A-Z]|\d{1,2})\b")          # "Tower B"
# "Even if there is no bump" became "only if you see a bump", "without medicine" became "with medicine", "a fever or a rash"
# became "a fever and a rash".
_EVEN_IF = re.compile(r"\b(?:(?P<even>even)|only)\s+(?:if|when)\b", re.I)
_WITH = re.compile(r"\b(?:(?P<without>without|with\s+no)|with)\b(?:\s+(?!with)[\w-]+){0,5}?\s+(?P<thing>medicine|medication|help|food|water|walker|crutches|cane|milk|sling|brace|splint|boot|mask|glove|sock|shoe|bandage|stocking|oxygen|pillow)s?\b", re.I)
_BOTH = re.compile(r"\b(?:if|when)\s+(?:you|your\s+(?:child|baby|son|daughter)|he|she|they)\s+(?:develops?|gets?|haves?|has|notices?|sees?)\s+(?P<one>[\w\s]{3,30}?)\s+(?P<how>and|or)\s+(?P<two>[\w\s]{3,30}?)"
                   r"(?=\s*(?:[,.;:]|$)|\s+(?:while|when|during|after|before)\b)", re.I)
_FROM = re.compile(r"\b(?:start|begin)(?:s|ing|ning)?\s+(?:[\w-]+\s+){0,4}?(?:at|from)\s+(?:(?:the|your|his|her)\s+)?(?P<end>toes|knee|foot|ankle|thigh|hip|hand|wrist|elbow|shoulder|neck|top|bottom|front|back|inside|outside)\b", re.I)


def _leaning(sentence: str, outside: str, under: list[str]) -> tuple[tuple[str, str, str], ...]:
    """"Increase fluids": {("0", "a", "increase")}. The opposites under a "not" are kept apart, because "do not lie down"
    is "sit up". Which knee or which fruit it is does not depend on that."""
    return (*((f"{which}{i}", m.lastgroup, m.group()) for which, texts in (("", [outside]), ("not ", under)) for text in map(lambda t: _COMPARED.sub(" ", t), texts)
              for i, pair in enumerate(OPPOSITES) for m in pair.finditer(text)),
            *((f"which {m[1].lower()}", m[2], m.group()) for m in _LABELLED.finditer(sentence)),
            *((f"which {i}", m.lastgroup, m.group()) for i, table in enumerate(KINDS) for m in table.finditer(sentence)),
            *(("level", "above" if m["above"] else "below", m.group()) for m in _LEVEL.finditer(sentence)),
            *(("even if", "even" if m["even"] else "only", m.group()) for m in _EVEN_IF.finditer(sentence)),
            *((f"with {m['thing'].lower().replace('medication', 'medicine')}", "without" if m["without"] else "with", m.group()) for m in _WITH.finditer(sentence)),
            *(("starts at", m["end"].lower(), m.group()) for m in _FROM.finditer(sentence)),
            *((f"both {sorted(words_in(m['one'] + ' ' + m['two']))}", m["how"].lower(), m.group()) for m in _BOTH.finditer(sentence)))


# Too common to say what a sentence is about.
_STOP = frozenset("""
a an the and or to of in on at for with by from as is are be been was were am it
its this that these those you your yours yourself we our us they their them he
she his her do does did not no nor if when while until unless than then so such
any all both each every some other another own can could may might must should
shall will would have has had having get gets got there here up down out off
over under above below about after before into onto through during because also just only
very too even still again once more most much many lot how what which who whom
whose per via include includes including develop develops experience feel feels
feeling give gives use using used put puts keep keeps kept make makes continue
right away immediately now new one go goes going time times maintain contain
containing amount amounts intake increasing despite long pass day days week weeks
hour hours month months minute minutes daily weekly hourly mg mcg meq ml g f c
gram grams liter liters litre litres pound pounds unit units puff puffs next
tomorrow avoid don't doesn't can't won't isn't aren't passing please anything something everything however ok okay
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
    text = re.sub(r"\bleave\s+((?:[\w-]+\s+){1,4}?)(?:on|in\s+place|alone|running)\b", r"do not remove \1", text, flags=re.I)
    text = re.sub(r"\b(?:stays?|remains?)\s+(?:on|in\s+place)(?=\s+(?:until|for)\b|\s*[.,;]|$)", "do not remove", text,
                  flags=re.I)
    text = re.sub(r"\bkeep\s+((?:(?:the|your|his|her|this|a|an)\s+)?(?!(?:eye|eyes|pressure|weight|hand|going|taking)\b)[\w-]+\s+(?:[\w-]+\s+)?)on\b(?!\s+(?:track|hand|ice|a|an|your|the|him|her|all|at\s+all|day|24)\b)",
                  r"do not remove \1", text, flags=re.I)
    text = re.sub(r"\bwith\s+((?:the|your|his|her)\s+(?:sling|splint|brace|boot|collar|mask|bandage|dressing|stockings?|immobilizer|walker)s?)\s+on\b", r"and do not remove \1", text, flags=re.I)
    # "Do not get it wet" is "keep it dry".
    text = re.sub(r"\b(?:do\s+not|don'?t|never)\s+(?:get|let)\s+((?:[\w'-]+\s+){1,4}?)(?:get\s+|become\s+)?wet\b", r"keep \1dry", text, flags=re.I)
    text = re.sub(r"\b(?:do\s+not|don'?t|never)\s+(?:let|get)\s+(?:any\s+)?water\s+(?:get\s+)?(?:in(?:to)?|on(?:to)?)\s+((?:[\w'-]+\s+){0,2}[\w'-]+)", r"keep \1 dry", text, flags=re.I)
    # "Do not break, crush or chew it" is "swallow it whole".
    text = re.sub(r"\b(?:do\s+not|don'?t|never)\s+(?:(?:break|crush|chew|split|cut|open)\b(?:,?\s+or\s+|,\s*)?)+(?:\s*(?:it|them|(?:the|your)\s+\w+))?(?=\s*(?:[.,;]|$))",
                  "swallow whole", text, flags=re.I)
    # A limit is no ban: "do not take more than 5 doses" is "at most 5 doses".
    text = re.sub(rf"\b(?:(?:do\s+not|don'?t|never)\s+(?:(?:take|give|use|have|drink|eat)\s+more\s+than\b|exceed\b|go\s+(?:over|above|past|beyond)\b)"
                  rf"|(?:no|not)\s+(?:more|greater|higher|longer|heavier)\s+than\b)(?=\s*{NUMBER}\b)", "at most", text, flags=re.I)
    text = re.sub(r"\btakes?\s+((?:your|the|his|her)\s+\w+)\s+away\b", r"relieve \1", text, flags=re.I)
    text = re.sub(r"\bthrow\s+((?:[\w'-]+\s+){1,4}?)(?:away|out)\b", r"discard \1", text, flags=re.I)
    text = re.sub(r"\b(?:step|get|stand)\s+on\s+(?:the|a|your)\s+scales?\b", "weigh yourself", text, flags=re.I)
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
ON_HOLD = (r"hold\s+(?!(?:for|on|onto|still|it|them|off|the\s+dose|this\s+dose|that\s+dose|an?\s+(?!dose)|pressure|steady"
           r"|(?:(?:the|a|your)\s+)?(?:hand\s?rail|rail|cane|walker|crutch(?:es)?|pillow|cloth|towel|tissue|gauze|ice|pad|cup|bottle|inhaler|spacer|pen|syringe|tube|mask|device)"
           r"|your\s+(?:breath|arm|leg|hand|head|baby|nose|stomach|belly|cheek|breast))\b)"
           r"(?![^.;]*\b(?:if|when|for\s+(?:a\s+)?(?:pulse|heart|top|blood|temperature))\b)")
_NOT_RE = re.compile(rf"\b(?:(?P<stop>{ON_HOLD}|stop\s+(?:taking|using))|(?:stop|quit|cease|discontinue)(?=\s+(?:smoking|vaping|drinking|driving|exercising|lifting|running|swimming|breastfeeding|chewing|wearing|eating)\b)"
                     r"|do\s+not|does\s+not|don'?t|doesn'?t|will\s+not|won'?t|cannot|can'?t|should\s+not|must\s+not|not"
                     r"|(?:is|are|was|were|has|have|had|did|should|must)n'?t"
                     r"|no\s+one|nobody|no|none|nothing|hold\s+off(?:\s+on)?|never|avoid"
                     r"|abstain\s+(?:\w+ly\s+)?from|stay\s+away\s+(?:\w+ly\s+)?from|refrain\s+from|without"
                     r"|unable\s+to|(?<!\bto\s)prevents?|(?:keeps?|stops?)\s+you\s+from"
                     r"|(?:stay|steer|keep)\s+(?:well\s+)?(?:clear|out)\s+of|stay\s+off|give\s+up|leave(?=[^.;]*\balone\b)"
                     r"|keep(?=[^.;]*?\b(?:away\s+from|off|out\s+of)\b))\b",
                     re.I)
# "No driving, swimming, or climbing ladders" forbids all three.
_LISTED = re.compile(r"(?:[^,;:.()]+,)+[^,;:.()]*?\b(?:or|nor)\s+[^,;:.()]+", re.I)
# "Avoid soups, cheese and salt substitutes" too, but not "avoid soups, cheese and call us"
_EVERY_ONE = re.compile(r"(?:[^,;:.()]+,)+[^,;:.()]*?\b(?:or|nor|and(?!\s+(?:drink|take|use|keep|call|eat|rest|wear|apply|change|check|continue"
                        r"|start|see|go|do|have|get|let|ask|put|walk|stay|make|wash|clean|then|no|never|follow|return|report|bring)\b))\s+[^,;:.()]+", re.I)
_ORDER = re.compile(r"(?:^|[,;:.])\s*(?:(?:and|so|then|but|you)\s+)*$", re.I)    # not "bruises with no cause, or black stool"
_OR = re.compile(r"\s+or\b", re.I)
_ASIDE = re.compile(r"\([^()\d.;:]{1,40}\)")
_CALL_IF = re.compile(r"\b(?:call|ring|phone|return|come\s+back|go\s+to|seek)\b[^.;]*\b(?:if|when|for)\b", re.I)
_CLAUSE = re.compile(r"[,;:.()]|\b(?:except|until|unless|if|when|once|while|because|but|then|even|and\s+(?:should|must|may|will|can))\b", re.I)


def _scopes(text: str) -> list[tuple[int, int]]:
    """The stretch of text each "not" governs: up to the end of its clause."""
    out = []
    for match in _NOT_RE.finditer(text):
        if match["stop"] and out and match.start() < out[-1][1]:
            continue                    # "do not stop taking it"
        every = _EVERY_ONE if match.group().lower() in ("avoid", "no", "without", "stop taking") else _LISTED
        listed = _ORDER.search(text, 0, match.start()) and every.match(text, match.end())
        end = _CLAUSE.search(text, listed.end() if listed else match.end())
        if end and end[0] == "(" and (aside := _ASIDE.match(text, end.start())):             # "do not take Benadryl (diphenhydramine) or ..."
            end = _CLAUSE.search(text, aside.end())
        if match.group().lower() == "no" and (_CALL_IF.search(text, 0, match.start()) or not listed and not _ORDER.search(text, 0, match.start())):
            end = _OR.search(text, match.end(), end.start() if end else len(text)) or end     # "call if no urine for 8 hours or vomiting"
        out.append((match.end(), end.start() if end else len(text)))
    return out


# ---------------------------------------------------------------------------
# reading a text

# A statement starts with what it is about ("The strips will come off"), an
# order starts with a verb or a "no". A statement still counts when it allows
# or demands something, or carries a number.
_STATEMENT = re.compile(r"(?:an?|some|most|many|the|this|these|those|it|they|that|your|you|we|both|there)\b"
                        r"|(?!(?:you|if|when|do|take|use|only|call)\b)(?:[\w-]+\s+){1,4}(?:can|may|will)\b|(?:only\s+)?one\s+of\b", re.I)
# What a hospital's computer prints around an order, and what somebody has or got.
_LABEL = re.compile(r"(?:(?:also|commonly)\s+known\s+as|brand\s+name|quantity|qty|refills?|disp(?:ense)?|what\s+changed|reason|last\s+(?:time\s+this\s+was\s+)?given"
                    r"|last\s+dose(?:\s+given)?|pharmacy|prescriber|ordered\s+by|start(?:ing)?\s+date)\s*:"
                    r"|(?:you|your\s+(?:child|baby|son|daughter))\s+(?:now\s+)?(?:have|has|got)\s+(?:an?|two|three|four)\s+(?:new\s+)?(?:pills?|medicines?|inhalers?|creams?|eye\s+drops?)\s+for\b"
                    r"|[a-z]+\s+is\s+(?:what|another\s+(?:word|name))\b"
                    r"|no\s+refills?\.?$"
                    r"|[^,;:]*\b(?:enclosed|attached|pending(?:\s+at\s+discharge)?)\.?$", re.I)
# "R TKR." and "DKA resolved." in front of the orders say what somebody had.
_HAD = re.compile(r"(?!.*\b(?:no|not|avoid|take|call|return|if|for|when|keep|do|until|stop|start|turn|put|use|drink|eat|wear|apply|change|see|go|come|wash|check|let|lie|sleep|give|bring|walk|rest|raise|hold|get)\b).*(?:\b(?:s/p|days\s+after\s+surgery|DKA|TIA|CVA|N?STEMI|MI|A-?fib|HFr?p?EF|CHF|COPD|PE|DVT"
                  r"|UTI|CAP|T[KH][RA]|ACL|lap\s+chole|nodule|delirium|seizure|[a-z]{3,}(?:itis|osis|emia|pathy)|concussion|hyperemesis|pre-?eclampsia|hernia|fractures?|fx|varicella|pregnant|neg(?:ative)?|resolv(?:ed|ing)|improv(?:ed|ing))\b)", re.I)
# "NEW: apixaban 5 mg tablet." in front of "Take 2 tablets ..."
_WHAT_IT_IS = re.compile(r"(?:(?:new|changed|continue|start|take)\s*:\s*)?[a-z][a-z -]*\s\d[\d.,/ -]*(?:mg|mcg|g|grams?|units?|mEq|%)?\s*(?:/\s*\d*\s*ml)?(?:\s+(?:[a-z]+ing|ER|XR|DR|with|[a-z]+)){0,3}"
                         r"\s+(?:tablet|capsule|solution|suspension|syrup|injection|pen|inhaler|cream|ointment|patch|device|drops|spray|powder)s?\.?", re.I)
_REASON = re.compile(r"\w+\s+(?:reduces?|lowers?|increases?|raises?|keeps?|causes?|impairs?|helps?|makes|means|prevents?|protects?)\b", re.I)
_HAPPENED = re.compile(r"(?:you|your\s+(?:child|baby|son|daughter)|they)\s+(?:have\s+)?(?:already\s+)?(?:had|got|received|were\s+given)\b"
                       r"|(?:(?:your|the)\s+)?(?:[\w-]+\s+){1,4}shows?\s+(?:that\b|an?\b|no\b)"
                       r"|(?!no\b|do\b|avoid\b)(?:[\w-]+\s+){1,6}(?:is|are|was|were|has\s+been|have\s+been)\s+\w+ed\b"
                       r"|(?:your|the)\s+(?:old|last|previous|former)\s+dose\s+(?:was|had\s+been)\b|(?:before\s+(?:this|now),?\s+)?you\s+used\s+to\b"
                       r"|.*\b(?:admitted|achieved|grew|showed)\b"
                       r"|(?:diagnosis|procedure|treated|what\s+(?:you\s+have|happened))\b"
                       r"|(?!during\b|nothing\b|anything\b|bring\b|ring\b)[a-z]+ing\s+(?:[\w-]+\s+){0,4}[\w-]+[.:]$"       # "Moving about."
                       r"|.*\sprescribed\.?$", re.I)
_ASKS = re.compile(r"\b(?:should|must)\b(?!\s*(?:[.;,!]|$))|\b(?:need\s+to|permitted|allowed|safe\s+(?:to|for|with|while|during|in))\b|\byou\s+(?:may|can|(?:do\s+not|don'?t|no\s+longer)\s+need)\b", re.I)


def _order(plain: str) -> frozenset[tuple[str, str]]:
    """"After the blood draw": {("after", "blood")}."""
    return frozenset((m[1].lower(), words[0]) for m in re.finditer(r"\b(before|after)\s+([^,;:.()]+)", plain, re.I)
                     if (words := _word_list(m[2]) or re.findall(r"\buse", m[2].lower())))


def _each_ing(forbidden: list[str]) -> list[str]:
    """"No driving, swimming, or climbing ladders": each of them is forbidden, and not only the first."""
    items = [item for part in forbidden for item in re.split(r",|\bor\b|\bnor\b", part) if re.match(r"\s*\w+ing\b", item)]
    return [words[0] for words in map(_word_list, items) if words]


def _items(sentence: str) -> tuple[tuple[str, frozenset[str]], ...]:
    """"No potassium supplements or salt substitutes" are two things. After "do not" the first one has a verb in it,
    and that may become another one."""
    out = []
    for ban in _BAN.finditer(sentence):
        listed = _WHY.split(ban[2])[0]
        listed = ended[0] if (ended := re.match(r".*?\b(?:or|nor)\s+[^,]+", listed, re.I)) else listed
        found = [item.strip() for item in re.split(r",|\bor\b|\band\b|/", listed)]
        if len(found) > 1:
            out += found if ban[1].lower() in ("no", "without", "avoid") else found[1:]
    return tuple((item, words) for item in out if (words := words_in(item)))


_SIGNS = re.compile(r"\b(?:for|if|when|with)\s+(?!any\s+of\b|you\s+have\s+any\b)((?:[^.;:()]|\.(?=\d))+)", re.I)


def _signs(sentence: str) -> tuple[tuple[str, frozenset[str]], ...]:
    """"Come back for fever, blue lips or trouble breathing": three reasons, one by one. The signs that have a name are
    facts already."""
    from .extract import _action, _symptom_positions
    found = next((m for m in _SIGNS.finditer(sentence) if _action(sentence[:m.start()])), None)
    items = [item.strip() for item in re.split(r",|(?<!\d)/|\bor\b|\band\b", found[1])] if found else []
    return tuple((item, words) for item in items
                 if (words := words_in(item) - _VAGUE) and not _symptom_positions(item)) if len(items) > 2 else ()


@lru_cache(maxsize=16384)
def _read(sentence: str, also: tuple[str, ...] = ()) -> dict:
    from .extract import _IN_THE_BLOOD, _drug_re, _drug_windows, _said, canonical_drug, plain_amounts         # the shared vocabulary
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
    states = _LABEL.match(sentence) or (_STATEMENT.match(sentence) or _REASON.match(sentence)) and all(a.unit in SIDES for a in amounts)
    return dict(
        words=frozenset(_word_list(plain)), amounts=amounts,
        drugs=frozenset(name for name, _ in _drug_windows(sentence, also)),
        clinics=tuple((role, _said(FOLLOWUP_ROLES, role, sentence))
                      for role in matching_keys(FOLLOWUP_ROLES, sentence)
                      if role not in ("lab", "imaging")),
        nots=frozenset([next((word for word in words if word not in _VAGUE), words[0]) for words in scopes if words]
                       + _each_ing([plain[a:b] for a, b in spans])),
        under=frozenset(word for words in scopes for word in words),
        lists=_items(sentence) or _signs(sentence), leans=_leaning(plain, outside, [plain[a:b] for a, b in spans]),
        free=frozenset(_word_list(outside)),
        tested=frozenset(canonical_drug(m[1]) for m in _drug_re(also).finditer(sentence) if _IN_THE_BLOOD.match(sentence, m.end())),
        doctors=frozenset(m[1].split()[-1].lower() for m in _DOCTOR.finditer(sentence)),
        tells=(asks or not (states or _HAPPENED.match(sentence))) and not sentence.endswith("?"),
        order=_order(plain))


def _stems(*words: str) -> frozenset[str]:
    return frozenset(_CANON.get(_stem(w), _stem(w)) for w in words)


_DOCTOR = re.compile(r"\b(?:Dr|DR|Doctor)\.?\s+((?:[A-Z][\w'-]+\s+){0,2}[A-Z][\w'-]+)")
_BAN = re.compile(r"\b(do\s+not|don'?t|avoid|never|no|without)\s+([^.;:()]+)", re.I)
_WHY = re.compile(r"\s(?:may|can|will|as|because|since|so|which|that|while|if|when|until|unless|for|with|during|after|before)\b", re.I)
_ENDING = _stems("skip", "stop", "forget")
_VAGUE = _stems("medicine", "take", "need")       # too common to pin a "not" on
_SKIPS = re.compile(r"(?:^|[,;:]\s*|\b(?:and|then)\s+)(?:please\s+)?(?:stop|skip|hold|omit|quit|discontinue|leave\s+out)\b", re.I)


def words_in(text: str) -> frozenset[str]:
    return frozenset(_word_list(_plain(text)))


# "Keep it dry for 48 hours, then remove it" is two instructions, and so is
# "do not smoke, and do not let anybody smoke near the oxygen".
_SECOND = re.compile(r"(?<!\band)(?<!\bby)(?<!\buntil)(?<!\bbefore)(?<!\bsince)(?<!\bfrom)(?:,|;)?\s+(?=(?:and\s+)?then\b)|;\s+"
                     r"|,\s+(?=and\s+(?:do\s+)?not\b|but\s+call\b)|\s+(?=and\s+(?:should|must)\s+not\b)", re.I)


_EACH_IS = re.compile(r"(?:each|every|one|the|your)\s+(?:pill|tablet|capsule|patch|puff)\s+(?:is|has|contains)\s+\d", re.I)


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
        # A short line of a list is one order, however many sentences it has. In a long paragraph only the neighbours count.
        short = len({other[1] for other in parts if other[0] == row}) <= 5
        near = [j for j, other in enumerate(parts)
                if j != i and other[0] == row and (short or abs(j - i) == 1 or other[1] == sentence or _EACH_IS.match(other[2]))]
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
        had = not any(other[0] == row for other in parts[:i]) and any(other[0] == row and other[1] != sentence for other in parts[i + 1:]) and (
            _WHAT_IT_IS.fullmatch(sentence) or all(a.unit in ("%", "mm") for a in seen["amounts"]) and _HAD.match(sentence))
        # A sign under "Call 911 for:" asks for a call, whatever its grammar.
        asks = bool(_action(sentence)) or bool(action) and bullet
        out.append(Line(part, sentence, **{
            **seen, "tells": not heading and not had and (asks or seen["tells"] and _read(sentence, also)["tells"])},
                        heading=heading, action=action, calls=_action(part), near=tuple(near),
                        about=about if about_row == row else ""))
    return out


# ---------------------------------------------------------------------------
# comparing two texts

# "12 kg (about 26 pounds)", "1.5 liters (about 6 cups)": one of the first is so many of the second.
_ABOUT = {("pounds", "kilograms"): 0.4536, ("cups", "litres"): 0.2366, ("cups", "mL"): 236.6, ("mL", "litres"): 0.001,
          ("ounces", "mL"): 29.57, ("ounces", "litres"): 0.02957, ("cups", "ounces"): 8, ("glasses", "litres"): 0.2366,
          ("glasses", "ounces"): 8}


_PARTS = re.compile(r"[,;:.]\s|\b(?:and(?!\s+(?:on\s+)?(?:mon|tues|wednes|thurs|fri|satur|sun)day)|then|but|or)\b", re.I)


_TIMES = ("minutes", "hours", "days")
_WHEN_FIRST = re.compile(r"((?:^|(?<=[.;:] ))(?:when(?:ever)?|if|while|once|after|before|for|in|at|on|every|each|during|twice)\b[^,.;:]{1,60}),\s", re.I)         # "When you wheeze, use the brown one."


@lru_cache(maxsize=8192)
def _together(text: str) -> tuple[tuple[str, frozenset[tuple[str, str]]], ...]:
    """What stands together in each part of a sentence: "bike after 2 weeks", "ice on your knee". Every thing has a kind
    if one is known: an amount has its unit, and ice and heat are one pair."""
    from .extract import plain_amounts
    return tuple((part.strip(), frozenset({("", word) for word in words_in(part) - _VAGUE}
                                          | {("time" if a.unit in _TIMES else a.unit, f"{a.value:g} {a.unit}") for a in amounts_in(plain_amounts(part)) if a.unit not in ("per day", *SIDES)}
                                          | {(which, f"{which} {side}") for which, side, _ in _leaning(_plain(part), _plain(part), [])}))
                 for part in _PARTS.split(_WHEN_FIRST.sub(r"\1 ", text)))


def swapped(ours: tuple[Line, ...], theirs: tuple[Line, ...]) -> tuple[str, str] | None:
    """"Bike after 2 weeks, run after 6 weeks" became "run after 2 weeks, bike after 6 weeks". Every number and every
    word is still there, so only what stands together can tell: each of two things has to be with the other's now."""
    def pairs(lines: tuple[Line, ...]) -> dict:
        return {(one, two): part for line in dict.fromkeys(lines) for part, things in _together(line.text) for one in things for two in things if one != two}
    was, now = pairs(ours), pairs(theirs)
    known = {one for one, _ in now}
    lost = sorted(pair for pair in was if pair not in now and {*pair} <= known)
    for u, v in lost:
        for x, y in lost:
            if u[0] == x[0] != "" and was[u, v] != was[x, y] and len({u, v, x, y}) == 4 \
                    and (u, y) in now and (x, v) in now and (u, y) not in was and (x, v) not in was:
                return was[u, v], now[u, y]
    return None


def first_of(lines: tuple[Line, ...]) -> str:
    """The medicine that comes first, where a text with two of them says so."""
    from .extract import _drug_re, canonical_drug
    text = " ".join(line.text for line in dict.fromkeys(lines))
    found = [(m.start(), m.end(), canonical_drug(m[1])) for m in _drug_re().finditer(text)]
    names = list(dict.fromkeys(name for _, _, name in found))
    for start, end, name in found if len(names) == 2 else ():
        if _IS_FIRST.match(text, end) or _STARTS_WITH.search(text, 0, start) or _AFTER_IT.search(text, 0, start):
            return name
        if _BEFORE_IT.search(text, 0, start):
            return names[1 - names.index(name)]
    return ""


_THE = r"(?:(?:the|your|a|an|one|two|\d)\s+){0,2}(?:[\w-]+\s*\(\s*)?$"
_IS_FIRST = re.compile(r"(?:\s+(?!is\b|and\b|or\b)[\w-]+){0,2}\s+first\b(?!\s+(?:\d|dose|day|week|few|time|sign|thing|of|visit|in\b|for\b))", re.I)
_STARTS_WITH = re.compile(rf"\b(?:first,?(?:\s+(?:use|take|give|inhale|put\s+in))?|(?:start|begin)(?:ing|ning)?\s+with)\s+{_THE}", re.I)
_AFTER_IT = re.compile(rf"\b(?:after|once|when)\s+(?:you\s+)?(?:have\s+)?(?:(?:use|take|using|taking|finish|finished|finishing)\s+)?{_THE}", re.I)
_BEFORE_IT = re.compile(rf"(?:\bbefore\s+(?:you\s+)?(?:(?:use|take|using|taking)\s+)?|\bfollowed\b[^.;]{{0,30}}?\bby\s+|\bthen\s+(?:use|take|start|begin)\s+){_THE}", re.I)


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

    def and_also(self, lines: list[Line]) -> "Place":
        """The same place with these lines too."""
        return replace(self, words=self.words.union(*(line.words for line in lines)), amounts=(*self.amounts, *(a for line in lines for a in line.amounts)),
                       drugs=self.drugs.union(*(line.drugs for line in lines)), clinics=self.clinics | {which for line in lines for which, _ in line.clinics},
                       group=(*self.group, *lines)) if lines else self

    def names(self, drug: str) -> bool:
        """"Insulin" is named where insulin glargine is."""
        return any(name == drug or name.startswith(drug + " ") for name in self.drugs)

    def has(self, amounts, outright: bool = False) -> bool:
        """Every one of these. What only counts if both say it may be left out, unless it is asked for `outright`."""
        return all(any(a.agrees(b) for b in self.amounts) or self._adds_up(a)
                   or not outright and a.unit in IF_BOTH_SAY and not any(b.unit == a.unit for b in self.amounts) for a in amounts)

    def _adds_up(self, total: Amount) -> bool:
        """"Two tablets, 20 mg each, 40 mg in all" is what "20 mg tabs, 2 tabs" says, and "18 mcg" what "18 mcg caps,
        1 cap" says."""
        for (one, other), factor in _ABOUT.items():
            if total.unit in (one, other) and any(
                    (by := factor if (total.unit, a.unit) == (one, other) else 1 / factor if (total.unit, a.unit) == (other, one) else 0)
                    and abs(total.value * by - a.value) <= 0.1 * a.value for a in self.amounts):
                return True
        if total.unit == "tablets" and any(a.unit == "in all" and a.value == total.value for a in self.amounts):
            return True           # "#12", and "you get 12 tablets"
        if total.unit == "tablets" and total.value == 1:
            units = {a.unit for a in self.amounts}
            return "tablets" not in units and bool(units & {"mg", "units", "mEq"})
        if total.unit == "mg" and any(abs(count.value * total.value - whole.value) < 1e-6 for count in self.amounts if count.unit == "tablets"
                                      for whole in self.amounts if whole.unit == "mg"):
            return True           # "10 mg tablets" in "2 tablets (20 mg in all)"
        return total.unit in ("mg", "units") and any(
            abs(count.value * each.value - total.value) < 1e-6
            for count in self.amounts if count.unit == "tablets"
            for each in self.amounts if each.unit == total.unit)

    def allows(self, line: Line, around: frozenset[str], same_word: bool = False) -> list[str]:
        """What `line` forbids and this place does not. `around` are the words
        said without a "not" next to `line` itself."""
        only = line.nots - line.free - around - _VAGUE - (frozenset().union(*(g.under for g in self.group)) if line.calls else frozenset())
        out = sorted(word for word in only                  # "skip lisinopril" forbids it too, without a "not"
                     if any(g.tells and word in g.free - g.under and (word in _ENDING or not _SKIPS.search(g.text)) for g in self.group))
        # In other words, and with no "not" at all: "put powder on the cut" for
        # "do not apply powder to the incision". Where the "not" is about
        # stopping only that word counts, because "do not skip a dose" and "take
        # every dose" are the same.
        if not out and not same_word and not self.line.nots and not (_SKIPS.search(self.line.text) and not line.nots & _ENDING):
            said = line.nots if line.nots & _ENDING else line.under
            # "With meals, hold if not eating" says "eating" both ways, so meeting it without a "not" means nothing.
            out = sorted((said & self.line.free) - line.free - _VAGUE - frozenset().union(*(g.under for g in self.group)))[:1]
        return out


class Finder:
    """Finds, for a sentence of one text, its place in the other."""

    def __init__(self, own: list[Line], other: list[Line]) -> None:
        self.own = own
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
            self.found[line.text] = self._find(line) if (place := self._find(line)).line else self._beside(line) or place
        return self.found[line.text]

    def _beside(self, line: Line) -> Place | None:
        """"Take them off only to wash" is a short line, and nothing in it is rare. But all of it stands where the
        sentence before it was found."""
        for j in line.near if len(line.words) > 1 else ():
            place = self._find(self.own[j])
            if place.line and line.words <= place.words and {name for name in line.drugs} <= place.drugs and place.has(line.amounts):
                return place
        return None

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
            if not line.nots and line.words and any(line.words <= other.under for other in place.group):
                continue      # "then remove it" is not "do not remove it"
            context = len(self.around[line.text] & place.words) / (len(place.words) or 1)
            here = (round(shared[i] + sum(weight[mark] for mark in both) + context
                          + (bool(line.nots) == bool(place.line.nots)) / 2
                          + (line.about == place.line.about) / 2, 9),
                    -len(place.marks))
            if rank is None or here > rank:
                best, rank = place, here
        return best
