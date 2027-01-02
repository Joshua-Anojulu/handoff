"""Medicines that no list knows.

The lists in `vocab.py` have some 800 names, and there are thousands. But a dose
belongs to a medicine, whatever that is called. So in "Silodosin 8 mg PO daily"
the word in front of the dose is a name, unless it is an everyday word or says
what kind of medicine it is, and from then on it is read like the names on the
lists, in both texts.
"""
from __future__ import annotations

import re
from functools import lru_cache

from .extract import NUM, _ROUTES, _dose, _drug_re, extract, normalise_frequency, segments
from .lines import _CANON, _STOP, _plain, _stem
from .schema import FactSet

_SOLD = (r"puffs?|sprays?|drops?|gtts?|tablets?|tabs?|capsules?|caps?|caplets?|patch(?:es)?|lozenges?"
         r"|suppositor(?:y|ies)|teaspoons?|tsp|tablespoons?|tbsp")
_COUNTED = rf"{_SOLD}|pills?"
_WEIGHED = r"mg|mcg|\u00b5g|(?:milli|micro)grams?|units?|iu|meq"
_DOSE = re.compile(
    rf"(?<![\w.,])(?:{NUM}\s*(?:to|-|\u2013|or)\s*)?{NUM}\s*"
    rf"(?P<unit>{_WEIGHED}|{_COUNTED}|g|grams?|ml|%)(?![\w/])", re.I)
# "Take 1 silodosin capsule", but not "an allergy pill", "take 8 mg of silodosin", "take 4 mg cyproheptadine PO".
_INSIDE = re.compile(rf"\b(?P<number>\d+|one|two|three|half)\s+(?P<name>[a-z][a-z-]+(?:\s+acid)?)\s+(?P<unit>{_SOLD})\b", re.I)
_OF = re.compile(r"\s+(?:(?:tablets?|capsules?|pills?)\s+)?of\s+(?:your\s+|the\s+)?(?:(?:ER|XR|SR|DR|EC)\s+)?([a-z][a-z-]+(?:\s+[a-z]+)?)"
                 r"(?:\s*\(([^()]+)\))?", re.I)
_BEHIND = re.compile(r"\s+([a-z][a-z-]+(?:\s+acid)?)\b", re.I)

# What a medicine comes as stands between its name and the dose, and is not part of the name. Nor is the way it is
# taken, or how strong a liquid is.
_FORM = (r"(?:tablets?|tabs?|capsules?|caps?|caplets?|cream|gel|lotion|ointment|solution|syrup|suspension|liquid"
         r"|powder|spray|patch(?:es)?|drops?|lozenges?|inhaler|pen|vial|syringe|injection|shot|oral|nasal|nose|topical"
         r"|ophthalmic|otic|spacer|infants?|children|junior|adult|baby|eye|ear|cough|skin|chewable|coated|enteric|extended|delayed|immediate|release|hcl"
         r"|film|insert|(?:auto-?)?injector|pump|hfa|dpi|mdi"
         r"|er|xr|sr|ec|xl|cr|la|dr|ir|odt|sc|im)")
_STRONG = rf"{NUM}\s*(?:{_WEIGHED}|g)\s*(?:/|per)\s*(?:\d+\s*)?ml"
_TAKEN = "|".join(pattern for patterns in _ROUTES.values() for pattern in patterns)
_UP_TO_THE_DOSE = re.compile(rf"(?:\([^()]*\)|\b{_FORM}\b|{_STRONG}|{_TAKEN}|[\s,:;(-])*$", re.I)
_BRACKET = re.compile(r"\(([^()]+)\)[\s,:;-]*$")
# "Silodosin for your prostate: 8 mg."
_PURPOSE = re.compile(r"^(.*\w.*?)\s+for\s+(?:your\s+|the\s+)?[a-z][a-z\s-]*[\s,:;(-]*$", re.I)
# A percentage says how strong something is that goes on the skin or into an eye. "Weight bearing 50%" is no medicine.
_ON_THE_SKIN = re.compile(rf"\b(?:cream|gel|lotion|ointment|solution|shampoo|foam|paste|patch(?:es)?|drops?|gtts?|spray"
                          rf"|{_ROUTES['topical'][0][2:]}\w*|skin|scalp|wound|eyes?|ears?)\b", re.I)
# These say which compound it is. Alone they name nothing.
_SALT = frozenset("""
succinate tartrate hydrochloride besylate mesylate maleate fumarate acetate citrate phosphate sulfate sulphate
bisulfate hyclate sodium potassium calcium chloride bromide carbonate bicarbonate gluconate oxide acid
""".split())
# What kind of medicine it is, or what it does. That is no name either, and a plain text is full of these.
_KIND = frozenset(_stem(word) for word in """
relaxant thinner killer painkiller reliever softener blocker inhibitor steroid antibiotic antihistamine antacid
laxative diuretic decongestant sedative supplement vitamin mineral hormone vaccine opioid narcotic stimulant
antidepressant anticoagulant antiviral antifungal antiemetic analgesic expectorant suppressant remedy treatment
prescription generic brand
""".split())
# Everyday words that can stand next to an amount, or in a ban, in any form: "take" is "taking" too. NSAIDs have a
# table of their own.
_EVERYDAY = frozenset(_stem(word) for word in """
take taken given give apply swallow chew inhale place hold add need drink drinks eats stir mixed dissolve instill
insert spread sprinkle squeeze pour draw start stop resume increase reduce raise change switch prescribed receive
received exceed exceeds exceeding reach reaches contain contains collect collects measures measured weighs equals
above below beyond between within around nearly roughly exactly total maximum minimum least most strength level
first second third last extra additional plus initial single double full usual current previous same dose doses
morning evening night noon midday breakfast lunch dinner supper bedtime nausea itching constipation heartburn
nightly orally subcutaneously scheduled needed tonight today once twice whole half partial bearing
monday tuesday wednesday thursday friday saturday sunday weekday weekend
water juice milk broth liquids fluids soda coffee salt protein calories carbohydrate carbohydrates carbs fiber fibre
fat cholesterol caffeine alcohol blood saline liquid powder food meat fish fruit forget miss finish need
bath baths shower showers stairs part risks chances anything nothing both these those them nsaid nsaids
wear melt dissolve breathe press change repeat film insert auto-injector autoinjector injector
flush snack bolus feed feeding drain cover wash gargle rinse soak rub inject clean except grapefruit
swish squirt smear spoon infuse hang offer suck crush roll shake warm thaw attach remove lift carry dilute split halve freeze store
wipe swab irrigate plug unplug charge strap wrap tape pack empty strip count tuck
elixir packet sachet capful dropperful ampule cartridge canister wafer troche gummy softgel gelcap enema implant device nebulizer foam shampoo paste mouthwash
milligram microgram gram milliliter millilitre eye ear nostril nose mouth lip skin arm leg hand foot knee side
""".split())


# "Do not take silodosin or iron." A ban names medicines without a dose.
_BAN = re.compile(r"\b(?:(?:do\s+not|don'?t|never|avoid|stop)\s+(?:take|taking)|discontinue)\s+(?:your\s+)?([^.;:()]+)", re.I)
_LAST = re.compile(r"\s(?:while|when|if|unless|until|within|before|after|during|for|with|without|as|because|due|in|on|at)\b", re.I)


# "Diverticulitis: 25 g of fiber a day" is no medicine.
_ILLNESS = re.compile(r"(?:itis|osis|emia|aemia|opathy|uria|algia|plasty|ectomy|ostomy|scopy)$")


def _everyday(word: str) -> bool:
    return word in _STOP or _stem(word) in _EVERYDAY


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z][a-z0-9-]*", _UP_TO_THE_DOSE.sub("", text).lower())


def _name(text: str, kinds: bool = False) -> str:
    """The name at the end of this text, or nothing. `kinds`: a kind of medicine will do, as in "do not take antacids"."""
    found = _words(text)
    if not found:
        return ""
    name, before = found[-1], found[-2] if found[1:] else ""
    if name in _SALT or before == "vitamin" and re.fullmatch(r"[a-k]\d{0,2}", name):
        return f"{before} {name}" if before and not _everyday(before) else ""     # "calcium citrate"
    if (len(name) < 4 or _ILLNESS.search(name) or _everyday(name) or _stem(name) in _KIND and not kinds or not name.replace("-", "").isalpha()
            or _stem(name) in _CANON or _plain(name) != name):
        return ""
    return name


def _in_front(before: str) -> str:
    """The name that a dose belongs to, in the words before it."""
    if (purpose := _PURPOSE.match(before)) and (name := _name(purpose[1])):
        return name
    if name := _name(before):
        return name
    if (bracket := _BRACKET.search(before)) and (name := _name(bracket[1])):
        return name                                                     # "your allergy pill (cyproheptadine) 10 mg"
    return _name(before[:before.rindex(":")]) if ":" in before else ""  # "Silodosin: take 8 mg"


def _behind(words: str, bracket: str | None) -> str:
    """The name in "20 mg of vilazodone by mouth", or in "20 mg of your mood medicine (vilazodone)"."""
    first, *second = words.split()
    if second and (_stem(second[0]) in _KIND or _CANON.get(_stem(second[0])) == _CANON[_stem("pill")]):
        return _name(bracket or "")
    return _name(words) or _name(first) or _name(bracket or "")


@lru_cache(maxsize=2048)
def unlisted(text: str) -> dict[str, tuple[bool, frozenset]]:
    """The names that no list has, with the doses they stand in front of. True for one in a sentence that can only be
    about a medicine."""
    sure, doses = {}, {}

    def note(name: str, certain: bool, dose: object) -> None:
        if name:
            sure[name] = sure.get(name, False) or certain
            doses.setdefault(name, set()).add(dose)

    for segment in segments(text):
        end, often = 0, normalise_frequency(segment)
        for dose in _DOSE.finditer(segment):
            before, behind, end = segment[end:dose.start()], segment[dose.end():], dose.end()
            if dose["unit"] == "%" and not _ON_THE_SKIN.search(segment):
                continue
            listed = {name.lower() for name in _drug_re().findall(before)}
            if listed and listed != {"insulin"}:
                continue                        # the dose belongs to a medicine that we know
            name, certain = _in_front(before), bool(often and re.fullmatch(f"{_WEIGHED}|{_COUNTED}", dose["unit"], re.I))
            if not name and (of := _OF.match(behind)):
                name = "" if _drug_re().search(behind[:of.end() + 20]) else _behind(*of.groups())
            elif not name and (next_to := _BEHIND.match(behind)) and not _drug_re().search(next_to[0]):
                name, certain = _name(next_to[1]), False
            note(name, certain, _dose(dose[0]))
        for dose in _INSIDE.finditer(segment):
            if not _drug_re().search(dose["name"]):
                note(_name(dose["name"]), bool(often), _dose(f"{dose['number']} {dose['unit']}"))
        for ban in _BAN.finditer(segment):
            for thing in re.split(r",|\band\b|\bor\b", _LAST.split(ban[1])[0]):
                if len(re.sub(r"\b(?:any|other|your|the|more)\b", "", thing).split()) < 3 and not _drug_re().search(thing):
                    note(_name(thing, kinds=True), False, "ban")            # and not "over-the-counter cold medicine"
    return {name: (sure[name], frozenset(doses[name])) for name in sure}


def _salts(text: str) -> dict[str, set[str]]:
    """Which compound of a medicine on the lists: {"metoprolol": {"tartrate"}}."""
    out: dict[str, set[str]] = {}
    for name in _drug_re().finditer(text):
        salt = re.match(r"\s+([a-z]+)", text[name.end():].lower())
        if salt and salt[1] in _SALT:
            out.setdefault(name[0].lower(), set()).add(salt[1])
    return out


def read_alike(original: FactSet, rewrite: FactSet) -> tuple[FactSet, FactSet]:
    """Both texts again, if one of them has such a name. It has to stand in the other text too, or another one has to
    stand there with the same dose, or there has to be no doubt. Otherwise it may be a word that we don't know."""
    before, after = original.written, rewrite.written
    if not (before and after):
        return original, rewrite                # the labels are facts without a text
    here, there = unlisted(before), unlisted(after)
    gone = {name for name in here if not _says(after, name)}
    new = {name for name in there if not _says(before, name)}
    names = (here.keys() | there.keys()) - gone - new
    gone = {name for name in gone if not _by_its_other_name(after, name, before)}
    new = {name for name in new if not _by_its_other_name(before, name, after)}
    names |= {name for name in gone if here[name][0] or any(here[name][1] & there[other][1] for other in new)}
    names |= {name for name in new if there[name][0] or any(there[name][1] & here[other][1] for other in gone)}
    was, now = _salts(before), _salts(after)
    for name in was.keys() & now.keys():
        if was[name] != now[name]:
            names |= {f"{name} {salt}" for salt in was[name] | now[name]}
    unsaid = tuple(f"{name} {salt}" for name in _SALTED for salt in sorted(_SALT)
                   if _bare(before, name) != _bare(after, name) and (_says(before, f"{name} {salt}") or _says(after, f"{name} {salt}")))
    if not unsaid and (not names or names <= set(original.also)):
        return original, rewrite
    also = tuple(sorted(names))
    return extract(original.text, also, unsaid), extract(rewrite.text, also, unsaid)


# The lists have these with their salt, because one is taken once a day and the other one twice.
_SALTED = ("metoprolol",)


def _bare(text: str, name: str) -> bool:
    """Is it named without its salt everywhere?"""
    return _says(text, name) and not re.search(rf"\b{name}\s+(?:{'|'.join(_SALT)})\b", text, re.I)


def _says(text: str, name: str) -> bool:
    return bool(re.search(rf"\b{re.escape(name)}\b", text, re.I))


def _by_its_other_name(text: str, name: str, own: str) -> bool:
    """"Tiotropium Respimat" is two names for one inhaler, so the other text may have only one of them."""
    beside = re.search(rf"\b([a-z][a-z-]+)\s+{re.escape(name)}\b", own, re.I)
    return bool(beside and _name(beside[1]) and not _drug_re().search(beside[1]) and _says(text, beside[1]))
