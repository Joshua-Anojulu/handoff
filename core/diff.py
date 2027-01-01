"""Compare two fact sets and classify every discrepancy.

Three classes, in increasing order of how much they should worry you:

  omission     the rewrite dropped an instruction. The person goes back and asks.
  fabrication  the rewrite invented an instruction. The person follows it.
  corruption   the rewrite kept the instruction and changed what it says. The
               person follows it, confidently, and it is wrong.

The fidelity score:

    F = 1 - (omissions + corruptions + fabrications) / facts_in_original

It can go below zero, because fabrication has no upper bound while the other
two are capped by the size of the original. That is left uncapped rather than
clamped, because a rewrite that invents more than it preserves deserves a
number that says so.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field, replace

from .amounts import IF_BOTH_SAY, SIDES, WITH_EACH_MEAL, Amount, amounts_in
from .extract import in_mg, stated_in
from .lines import Finder, Line, words_in
from .names import read_alike
from .schema import CRITICAL_VALUE_INDEX, VALUE_LABELS, Fact, FactSet
from .vocab import ACTION_SEVERITY

CORRUPTION_WEIGHT = 2.0


@dataclass(frozen=True)
class Discrepancy:
    kind: str                 # omission | corruption | fabrication | softening
    fact_kind: str
    identity: tuple
    field: str = ""
    was: object = None
    now: object = None
    note: str = ""
    was_span: str = ""        # the sentence in the original, if there is one
    now_span: str = ""        # the sentence in the rewrite, if there is one
    named: bool = False       # the other text has this medicine too, but not as something to take

    @property
    def key(self) -> tuple:
        return (self.fact_kind, self.identity)

    @property
    def values(self) -> tuple[str, str]:
        """What changed into what, as it may stand in the two texts."""
        return tuple("" if value in (None, "") else _show(value).strip('"')
                     for value in (self.was, self.now))

    def what(self) -> str:
        """The field and its old value, for a list: "the schedule (every 6 hours)"."""
        label = _PLAIN_FIELD.get(self.field, self.field).removesuffix(" for")
        return f"the {label} ({self.values[0]})"

    def message(self) -> str:
        """What is wrong, for a person and for the model that has to mend it."""
        if self.fact_kind == "line":
            return self._line_message()
        subject = self._subject()
        if self.field == "wording":
            return _sentence(f"{subject} is there in other words.")
        if self.kind == "omission":
            return _sentence(f"{subject} is missing from the rewrite.")
        if self.kind == "fabrication":
            return _sentence(f"{subject} is not in the original.")
        what = f"the {_PLAIN_FIELD.get(self.field, self.field)} {subject}"
        if self.now in (None, ""):
            return _sentence(f"{what} is gone. It was {_show(self.was)}.")
        if self.was in (None, ""):
            return _sentence(f"{what} is new. It is {_show(self.now)}.")
        return _sentence(f"{what} changed from {_show(self.was)} to {_show(self.now)}."
                         + (f" {self.note}" if self.note else ""))

    def _subject(self) -> str:
        name, *number = self.identity
        if self.fact_kind == "follow_up":
            return f"the {name} appointment" + (f" number {number[0]}" if number[0] > 1 else "")
        return {"red_flag": f'the warning sign "{name}"', "medication": f"taking {name}" if self.named else name,
                "restriction": f"the restriction on {name}"}.get(self.fact_kind, str(name))

    def _line_message(self) -> str:
        """For what the second reading found. It quotes, since it has no name for it."""
        quote = f'"{self.identity[0]}"'
        if self.kind == "omission":
            return f"The rewrite has nothing like {quote}"
        if self.kind == "fabrication":
            return f"The rewrite adds {quote}"
        if self.field == "not":
            return f'{"A" if self.now else "The"} "not" is {"gone from" if self.was else "new in"} {quote}'
        if not self.now:
            return f'"{self.was}" is gone from {quote}'
        if not self.was:
            return f'"{self.now}" is new in {quote}'
        return f'"{self.was}" became "{self.now}" in {quote}'

    def as_dict(self) -> dict:
        return {"kind": self.kind, "fact_kind": self.fact_kind,
                "identity": list(self.identity), "field": self.field,
                "was": self.was, "now": self.now, "message": self.message(),
                "was_span": self.was_span, "now_span": self.now_span}


# How the fields of a fact are called in a sentence, with the preposition.
_PLAIN_FIELD = {
    "dose": "dose for", "dose maximum": "upper end of the dose for", "unit": "unit for",
    "route": "way of taking", "frequency": "schedule for",
    "duration (days)": "number of days for", "duration": "end point for",
    "daily ceiling": "daily limit for", "hold rule": "rule for",
    "second-phase dose": "later dose for", "second-phase frequency": "later schedule for",
    "second-phase duration (days)": "later number of days for",
    "second-phase duration": "second step for", "window (days)": "number of days until",
    "action": "action for", "threshold": "limit for", "limit": "weight limit in",
    "condition": "condition of",
}


# What a warning sign asks for, as a person would say it.
_PLAIN_ACTION = {"emergency": "go to the emergency room or call 911",
                 "call urgently": "call right away", "call": "call at some point"}


def _sentence(text: str) -> str:
    return text[:1].upper() + text[1:]


def _show(value: object) -> str:
    if value in (None, ""):
        return "unstated"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    text = _PLAIN_ACTION.get(str(value), str(value))
    text = re.sub(r"^(?!1 )[\d.]+ (?:tablet|puff|unit|drop|spray)$", r"\g<0>s", text)
    return f'"{text}"' if text[:1].isalpha() and " " in text else text


@dataclass
class DiffResult:
    original_count: int
    rewrite_count: int
    omissions: list[Discrepancy] = field(default_factory=list)
    corruptions: list[Discrepancy] = field(default_factory=list)
    fabrications: list[Discrepancy] = field(default_factory=list)
    softenings: list[Discrepancy] = field(default_factory=list)

    @property
    def errors(self) -> list[Discrepancy]:
        return self.omissions + self.corruptions + self.fabrications

    @property
    def fidelity(self) -> float:
        if self.original_count == 0:
            return 1.0 if self.rewrite_count == 0 else 0.0
        return 1.0 - len(self.errors) / self.original_count

    @property
    def weighted_fidelity(self) -> float:
        """Corruptions counted at `CORRUPTION_WEIGHT`, the rest at 1.

        A missing instruction sends someone back to ask. A wrong one does not.
        """
        if self.original_count == 0:
            return 1.0 if self.rewrite_count == 0 else 0.0
        penalty = (len(self.omissions) + len(self.fabrications)
                   + CORRUPTION_WEIGHT * len(self.corruptions))
        return 1.0 - penalty / self.original_count

    @property
    def clean(self) -> bool:
        return not self.errors

    def constraints(self) -> list[str]:
        """The discrepancy list as instructions, for the repair round."""
        return [d.message() for d in
                self.corruptions + self.fabrications + self.omissions]

    def summary(self) -> str:
        return (f"{self.original_count} facts, fidelity {self.fidelity:.3f} "
                f"(weighted {self.weighted_fidelity:.3f}): "
                f"{len(self.omissions)} omitted, {len(self.corruptions)} corrupted, "
                f"{len(self.fabrications)} fabricated")

    def as_dict(self) -> dict:
        return {
            "original_count": self.original_count,
            "rewrite_count": self.rewrite_count,
            "fidelity": round(self.fidelity, 4),
            "weighted_fidelity": round(self.weighted_fidelity, 4),
            "omissions": [d.as_dict() for d in self.omissions],
            "corruptions": [d.as_dict() for d in self.corruptions],
            "fabrications": [d.as_dict() for d in self.fabrications],
            "softenings": [d.as_dict() for d in self.softenings],
        }


def _severity_note(fact_kind: str, field_name: str, was: object, now: object) -> str:
    if fact_kind != "red_flag" or field_name != "action":
        return ""
    before = ACTION_SEVERITY.get(str(was), 0)
    after = ACTION_SEVERITY.get(str(now), 0)
    if after < before:
        return "That is less than the original asks for."
    if after > before:
        return "That is more than the original asks for."
    return ""


def compare_facts(original: Fact, rewrite: Fact) -> list[Discrepancy]:
    """Field-by-field, splitting safety-critical changes from wording changes."""
    out: list[Discrepancy] = []
    critical = CRITICAL_VALUE_INDEX.get(original.kind, ())
    labels = VALUE_LABELS.get(original.kind, ())
    same_dose = original.kind == "medication" and _same_dose(original, rewrite)
    for index, (was, now) in enumerate(zip(original.value, rewrite.value)):
        if was == now or same_dose and index < 3:
            continue
        label = labels[index] if index < len(labels) else f"field {index}"
        if label == "threshold" and _same_limit(str(was), str(now)):
            continue
        if label == "frequency" and {was, now} == {"", "three times daily"} \
                and re.search(WITH_EACH_MEAL, original.span + rewrite.span, re.I):
            continue          # "with meals" and "with every meal"
        kind, note = "corruption", _severity_note(original.kind, label, was, now)
        if index not in critical and not (was and now):
            kind, note = "softening", ""        # the route may go unsaid, but not become another
        elif now in (None, "") and was not in (None, ""):
            # The value was stated and is now absent. That is a dropped
            # constraint, not a rewording, so it counts as a corruption.
            note = ""
        out.append(Discrepancy(kind, original.kind, original.identity, label,
                               was, now, note, original.span, rewrite.span))
    return out


def _same_limit(was: str, now: str) -> bool:
    """"Over 100.4 F" and "over 38 C" are one fever."""
    here, there = amounts_in(was), amounts_in(now)
    return len(here) == len(there) == 1 and here[0].agrees(there[0])


def _same_dose(original: Fact, rewrite: Fact) -> bool:
    """"20 mg tabs, 2 tabs" and "two tablets, 20 mg each": each text has the amount that the other one names first.
    Whether any amount got lost is a question for the second reading."""
    was, now = in_mg(*original.value[:3]), in_mg(*rewrite.value[:3])
    return bool(was[0] and now[0]) and was in rewrite.amounts and now in original.amounts


def diff(original: FactSet, rewrite: FactSet) -> DiffResult:
    original, rewrite = read_alike(original, rewrite)
    before, after = original.by_key(), rewrite.by_key()
    result = DiffResult(original_count=len(original), rewrite_count=len(rewrite))

    for key, fact in before.items():
        if key not in after:
            result.omissions.append(
                Discrepancy("omission", fact.kind, fact.identity, named=_named(fact, rewrite),
                            note=fact.span, was_span=fact.span))
            continue
        for item in compare_facts(fact, after[key]):
            item = replace(
                item, was_span=stated_in(original, key, item.field, item.was) or item.was_span,
                now_span=stated_in(rewrite, key, item.field, item.now) or item.now_span)
            (result.softenings if item.kind == "softening"
             else result.corruptions).append(item)

    for key, fact in after.items():
        if key not in before:
            result.fabrications.append(
                Discrepancy("fabrication", fact.kind, fact.identity, named=_named(fact, original),
                            note=fact.span, now_span=fact.span))

    if original.lines and rewrite.lines:
        _second_reading(original, rewrite, result)
    for name in ("omissions", "corruptions", "fabrications", "softenings"):
        setattr(result, name, [_as_it_stands(item, original.before, rewrite.before) for item in getattr(result, name)])
    return result


def _as_it_stands(item: Discrepancy, original: dict[str, str], rewrite: dict[str, str]) -> Discrepancy:
    """With every sentence as the two texts have it, and not as it was read."""
    quoted = item.identity
    if item.fact_kind == "line":
        quoted = ((rewrite if item.kind == "fabrication" else original).get(quoted[0], quoted[0]),)
    return replace(item, identity=quoted, was_span=original.get(item.was_span, item.was_span),
                   now_span=rewrite.get(item.now_span, item.now_span))


def _named(fact: Fact, other: FactSet) -> bool:
    """"Do not take iron" became "take iron": then iron is no news, but taking it is."""
    return fact.kind == "medication" and re.search(rf"\b{re.escape(fact.identity[0])}\b", other.written, re.I) is not None


# ---------------------------------------------------------------------------
# the second reading

def _second_reading(original: FactSet, rewrite: FactSet, result: DiffResult) -> None:
    """Go over the same two texts line by line (see `lines.py`).

    It does two things. Where the first reading says something is missing, it
    looks whether the line is there after all, in words the tables do not know.
    And it reports what the first reading has no eyes for: a dropped line that
    fits no family, a changed number, a name that is gone, a lost "not".
    """
    there = Finder(original.lines, rewrite.lines)
    back = Finder(rewrite.lines, original.lines)

    def settle(items: list[Discrepancy], found) -> list[Discrepancy]:
        kept = []
        for item in items:
            if found(item):
                result.softenings.append(Discrepancy(
                    "softening", item.fact_kind, item.identity, "wording",
                    was_span=item.was_span, now_span=item.now_span))
            else:
                kept.append(item)
        return kept

    result.omissions = settle(result.omissions, lambda d: _still_there(
        original.by_key()[d.key], original, there))
    result.fabrications = settle(result.fabrications, lambda d: _still_there(
        rewrite.by_key()[d.key], rewrite, back))
    result.corruptions = settle(result.corruptions, lambda d: d.now in (None, "")
                                and _still_said(d, original, there))
    _compare_lines(original, rewrite, there, back, result)


def _line_of(facts: FactSet, span: str) -> Line | None:
    return next((line for line in facts.lines if line.sentence == span), None)


def _still_there(fact: Fact, facts: FactSet, finder: Finder) -> bool:
    """Is a fact the first reading missed on its line in the other text?"""
    line = _line_of(facts, fact.span)
    if line is None or fact.kind == "medication":
        return False          # a medicine that is not named is not there
    place = finder.find(line)
    return (place.line is not None and words_in(fact.said) <= place.words
            and place.has(line.amounts)
            and (fact.kind != "red_flag" or place.line.action == line.action))


def _still_said(item: Discrepancy, facts: FactSet, finder: Finder) -> bool:
    """Is a value the first reading missed on the line it belongs to?"""
    line = _line_of(facts, item.was_span)
    place = finder.find(line) if line else None
    if place is None or place.line is None:
        return False
    if "(days)" in item.field:
        return place.has([Amount(float(item.was), "days")])
    words, amounts = words_in(str(item.was)), amounts_in(str(item.was))
    # A bare "500" or "mg" says too little to be looked up.
    return bool(words or amounts) and words <= place.words and place.has(amounts)


def _claimed(own: FactSet, there: Finder, other: FactSet, back: Finder) -> set[str]:
    """Lines of `own` that a line of the other text belongs to.

    Such a line is neither dropped nor added, even when its own words are too
    few or too many to find it: "do not taper" and "do not lower the dose bit
    by bit". But only a line that is nobody else's counterpart can vouch for
    it. "Ketones in your pee" is a warning sign and no proof that "check your
    urine for ketones" is still there.
    """
    partners: dict[str, set[str]] = {}
    for line in own.lines:
        if (place := there.find(line)).line:
            partners.setdefault(place.line.text, set()).add(line.text)
    out = set()
    for line in other.lines:
        place = back.find(line)
        if place.line and not line.heading and partners.get(line.text, set()) <= {place.line.text}:
            # One sentence may have become two: "use your home oxygen all the
            # time. Set it at 2 litres per minute." But a part with a number or
            # a "not" of its own is only there if that is there too. And "if you
            # miss a dose" is no proof that "call the clinic for a missed dose" is.
            own_place = there.at[line.text]
            out |= {part.text for part in place.group
                    if (not part.calls or any(g.calls for g in own_place.group)) and (
                        part is place.line
                        or part.words and 2 * len(part.words & line.words) >= len(part.words)
                        and part.nots <= line.words and own_place.has(part.amounts))}
    return out


def _compare_lines(original: FactSet, rewrite: FactSet, there: Finder,
                   back: Finder, result: DiffResult) -> None:
    reported = {item.key for item in result.errors}

    def open_lines(facts: FactSet) -> list[Line]:
        """Lines worth comparing: they tell something to do, and the first
        reading has not already reported a fact from them."""
        return [line for line in facts.lines if line.tells
                and not facts.sources.get(line.sentence, set()) & reported]

    def known(facts: FactSet, line: Line) -> bool:
        """The first reading made something of this instruction. For the second
        half of a sentence only a medicine counts: "no screens for 24 hours,
        then limit screen time" is read as the ban alone."""
        keys = facts.sources.get(line.sentence, set())
        return bool(keys) and (line.sentence.startswith(line.text)
                               or any(key[0] == "medication" or (said := facts.by_key()[key].said) and said in line.text
                                      for key in keys))

    changes: dict[tuple[str, str], list] = {}      # (line, field) -> [was, now, spans]

    def note(quoted: str, field_name: str, was="", now="", was_span="", now_span=""):
        row = changes.setdefault((quoted, field_name), ["", "", "", ""])
        for index, value in enumerate((was, now, was_span, now_span)):
            row[index] = row[index] or value

    claimed = (_claimed(original, there, rewrite, back)
               | _claimed(rewrite, back, original, there))

    def look(facts: FactSet, finder: Finder, other: Finder, missing: list, kind: str) -> None:
        """One direction. What is in these lines and not at their place in the
        other text is gone when we come from the original, new otherwise."""
        gone = kind == "omission"
        sides = {amount for line in (original if not gone else rewrite).lines for amount in line.amounts
                 if amount.unit in SIDES}
        for line in open_lines(facts):
            place = finder.find(line)
            if place.line is None:
                if not known(facts, line) and line.text not in claimed:
                    missing.append(Discrepancy(
                        kind, "line", (line.text,),
                        **{"was_span" if gone else "now_span": line.text}))
                continue
            ours, theirs = (line, place.line) if gone else (place.line, line)
            side, spans = "was" if gone else "now", {"was_span": ours.text,
                                                    "now_span": theirs.text}
            for amount in line.amounts:
                if not gone and amount.daily and not any(
                        other.unit.startswith("per ") for other in place.amounts):
                    continue      # "each day" added to advice that named no pace
                if amount.unit in IF_BOTH_SAY and not any(other.unit == amount.unit for other in place.amounts):
                    continue      # "every Sunday" for "weekly", or "in the morning" for "once a day"
                if re.match(WITH_EACH_MEAL, amount.said, re.I) and "meal" in place.line.text:
                    continue      # "with meals" and "with every meal"
                if not gone and amount.unit in SIDES and amount in sides \
                        and not any(other.unit in SIDES for other in place.amounts):
                    continue      # "the harvest leg" is the left one, as another sentence says
                if not place.has([amount]):
                    note(ours.text, "number", **{side: str(amount)}, **spans)
            for when, what in line.order if gone else ():
                turned = {"before": "after", "after": "before"}[when]
                if (turned, what) in place.line.order and (when, what) not in place.line.order:
                    note(ours.text, "number", was=when, now=turned, **spans)
            for item, words in line.lists if gone else ():
                if not words & place.words:
                    note(ours.text, "name", was=item, **spans)
            for name in sorted(n for n in line.drugs if not place.names(n)):
                note(ours.text, "name", **{side: name}, **spans)
            for which, said in line.clinics:
                if which not in place.clinics and not words_in(said) <= place.words:
                    note(ours.text, "name", **{side: which}, **spans)
            for word in place.allows(line, finder.around[line.text]):
                if gone or word not in ours.under:       # not new if it was there
                    note(ours.text, "not", **{side: word}, **spans)
            # A line that lost its "not" may no longer be the one its original
            # finds. It still finds its original.
            if line.text in other.at:
                for word in other.at[line.text].allows(
                        place.line, other.around[place.line.text], same_word=True):
                    if word not in line.under:
                        note(ours.text, "not", **{"now" if gone else "was": word}, **spans)

    look(original, there, back, result.omissions, "omission")
    look(rewrite, back, there, result.fabrications, "fabrication")

    for (quoted, field_name), (was, now, was_span, now_span) in changes.items():
        result.corruptions.append(Discrepancy(
            "corruption", "line", (quoted,), field_name, was, now,
            was_span=was_span, now_span=now_span))


def aggregate(results: list[DiffResult]) -> dict:
    """Corpus-level numbers. Facts are pooled rather than averaged over notes,
    so a long note counts for more than a short one, which is the behaviour you
    want when the question is 'how often does this lose a fact'."""
    facts = sum(r.original_count for r in results)
    omissions = sum(len(r.omissions) for r in results)
    corruptions = sum(len(r.corruptions) for r in results)
    fabrications = sum(len(r.fabrications) for r in results)
    errors = omissions + corruptions + fabrications
    clean = sum(1 for r in results if r.clean)
    return {
        "notes": len(results),
        "facts": facts,
        "omissions": omissions,
        "corruptions": corruptions,
        "fabrications": fabrications,
        "pooled_fidelity": round(1.0 - errors / facts, 4) if facts else None,
        "pooled_weighted_fidelity": round(
            1.0 - (omissions + fabrications + CORRUPTION_WEIGHT * corruptions) / facts, 4
        ) if facts else None,
        "mean_note_fidelity": round(sum(r.fidelity for r in results) / len(results), 4)
        if results else None,
        "clean_notes": clean,
        "clean_note_rate": round(clean / len(results), 4) if results else None,
    }
