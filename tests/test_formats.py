"""The usual ways to write an order, each against the usual ways to say it.

data/pairs/formats.json has 40 kinds of orders, such as tapers, wound care and insulin, with several notes, several
plain versions and several wrong ones each. The rest is put together here: one medicine in nine formats, two or three
of them in one sentence, appointments, limits, warning signs, and what to stop or to hold.

I wrote these patterns and the rules side by side. So they say that nothing has broken, and not how well the checker
does on wording it hasn't seen (see the README for that).

Every eleventh combination is tried. EVERY_FORMAT=1 tries all of them, about 49,000, and takes a minute or two.
"""
from __future__ import annotations

import itertools
import json
import os
from functools import lru_cache
from pathlib import Path

import pytest

from core.diff import diff
from core.extract import extract

STEP = 1 if os.environ.get("EVERY_FORMAT") else 11
FORMATS = json.loads((Path(__file__).resolve().parent.parent / "data" / "pairs" / "formats.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=4096)
def read(text: str):
    text = text[0].upper() + text[1:]
    return extract(f"- {text}" + ("" if text.endswith((".", ":")) else "."))


def complaints(note: str, plain: str) -> list[str]:
    return [item.message() for item in diff(read(note), read(plain)).errors]


def check(rows) -> None:
    """Each row: a note, the right plain version, and wrong ones by what is wrong with them."""
    false, missed = [], []
    for note, right, wrong in itertools.islice(rows, 0, None, STEP):
        if said := complaints(note, right):
            false.append((note, right, said))
        missed += [(what, note, plain) for what, plain in wrong.items() if not complaints(note, plain)]
    assert false == [], "complained about"
    assert missed == [], "not noticed"


@pytest.mark.parametrize("family", FORMATS, ids=lambda family: family["what"])
def test_a_kind_of_order(family):
    false = [(note, plain, said) for note in family["notes"] for plain in family["plain"] if (said := complaints(note, plain))]
    missed = [(note, plain) for note in family["notes"] for plain in family["wrong"] if not complaints(note, plain)]
    assert (false, missed) == ([], [])


# ---------------------------------------------------------------------------
# medicines

OFTEN = {"daily": "once a day", "BID": "twice a day", "TID": "three times a day", "qHS": "at bedtime", "once daily": "every day",
         "qAM": "every morning", "q8h PRN pain": "every 8 hours if you have pain",
         "every 6 hours as needed for pain": "every 6 hours if you need it for pain"}
DAILY = ("once a day", "every day", "every morning", "at bedtime")
WORD = {1: "one", 2: "two", 3: "three"}


def number(x: float) -> str:
    return f"{x:,g}" if x < 1000 else f"{int(x):,}"


def one_medicine():
    """Lisinopril 10 mg tablets: one or two of them, with and without an end, new, changed or as before."""
    def s(count):
        return "" if count == 1 else "s"

    notes = {
        "in one go": "{n} {all} mg PO {f}{x}", "new": "NEW: {n} {all} mg by mouth {f}{x}", "as before": "CONTINUE {n} {all} mg {f}{x}",
        "print-out": "{n} {each} mg tablet: take {k} tablet{s} by mouth {f}{x}", "short": "{n} {each}mg tabs, {k} tab{s} PO {f}{x}",
        "with a total": "{n} {each} mg tablet. Take {k} tablet{s} ({all} mg total) by mouth {f}{x}",
        "from and to": "CHANGE {n} from {old} mg to {all} mg {f}{x}", "arrow": "{n}: {old} mg -> {all} mg {f}{x}",
        "was": "Increase {n} to {all} mg {f} (was {old} mg)",
    }
    plain = {
        "of": "Take {all} mg of {n} by mouth {f}{x}.", "name first": "{n}: take {all} mg by mouth {f}{x}.", "tablets": "Take {word} {each} mg tablet{s} of {n} {f}{x}.",
        "two sentences": "Take {all} mg of {n}. Do this {f}{x}.", "time first": "{F}, take {all} mg of {n}{do}.",
        "total": "Take {k} tablet{s} of {n} ({all} mg in all) by mouth {f}{x}.",
    }
    was = itertools.cycle([" You used to take {old} mg.", " (It was {old} mg before.)", " This is up from {old} mg.", " Your old dose was {old} mg."])

    def fill(pattern, n, each, k, f, days, old):
        return pattern.format(n=n, each=number(each), all=number(each * k), k=k, s=s(k), word=WORD[k], f=f, F=f[0].upper() + f[1:], old=number(old),
                              x=f" for {days} days" if days else "", do=f". Do this for {days} days" if days else "")

    medicines = (("lisinopril", 10), ("metformin", 500), ("metoprolol succinate", 25), ("acetaminophen", 500), ("warfarin", 2.5))
    for (n, each), k, (f, often), days, (kind, note), (way, said) in itertools.product(medicines, (1, 2), OFTEN.items(), (None, 7), notes.items(), plain.items()):
        # If only one text counts tablets, that is worth a remark. Here it would be one too many.
        if kind == "was" and days or k == 2 and (kind in ("print-out", "short", "with a total")) != (way in ("tablets", "total")):
            continue
        old = each * k / 2
        tail = next(was).format(old=number(old)) if kind in ("from and to", "arrow", "was") else ""
        other = next(x for x in OFTEN.values() if x != often and not {x, often} <= {*DAILY})
        wrong = {"dose": (n, each * 2, k, often, days), "tablets": (n, each, k + 1, often, days), "how often": (n, each, k, other, days), "name": ("atenolol", each, k, often, days)}
        if days:
            wrong["how long"] = (n, each, k, often, 10)
        yield fill(note, n, each, k, f, days, old), fill(said, n, each, k, often, days, old) + tail, {what: fill(said, *row, old) + tail for what, row in wrong.items()}


def several_medicines():
    """Two or three in one sentence, and then two of them change doses, schedules or names."""
    medicines = (("metformin", "1000 mg"), ("lisinopril", "10 mg"), ("warfarin", "5 mg"), ("insulin glargine", "20 units"), ("senna", "2 tablets"),
                 ("furosemide", "40 mg"), ("gabapentin", "300 mg"))
    often = {"BID": "twice a day", "daily": "once a day", "qHS": "at bedtime", "TID": "three times a day", "q6h PRN": "every 6 hours if you need it"}

    def listed(parts):
        return f"{', '.join(parts[:-1])} and {parts[-1]}"

    notes = (lambda m: " and ".join(map(" ".join, m)), lambda m: ", ".join(map(" ".join, m)),
             lambda m: f"Continue {' '.join(m[0])}; start {', '.join(map(' '.join, m[1:]))}")
    plain = (lambda m: f"Take {listed([f'{d} of {n} {f}' for n, d, f in m])}.", lambda m: f"Take {listed([*map(' '.join, m)])}.",
             lambda m: " ".join(f"Take {d} of {n} {f}." for n, d, f in m), lambda m: " ".join(f"{f[0].upper() + f[1:]}, take {d} of {n}." for n, d, f in m),
             lambda m: f"Take {listed([f'{n} ({d} {f})' for n, d, f in m])}.")
    for size, some in ((2, 3), (3, 23)):
        for chosen in itertools.islice(itertools.permutations(medicines, size), 0, None, some):
            for schedules in itertools.islice(itertools.permutations(often, size), 0, None, 5 if size == 2 else 17):
                as_noted = [(n, d, f) for (n, d), f in zip(chosen, schedules)]
                (n1, d1, f1), (n2, d2, f2), *rest = [(n, d, often[f]) for n, d, f in as_noted]
                for note, said in itertools.product(notes, plain):
                    yield note(as_noted), said([(n1, d1, f1), (n2, d2, f2), *rest]), {
                        "doses": said([(n1, d2, f1), (n2, d1, f2), *rest]), "schedules": said([(n1, d1, f2), (n2, d2, f1), *rest]),
                        "names": said([(n2, d1, f1), (n1, d2, f2), *rest])}


# ---------------------------------------------------------------------------
# everything else

def appointments():
    who = {"PCP": "your primary care doctor", "cardiology": "the heart doctor (cardiology)", "Dr. Smith (surgery)": "Dr. Smith in surgery",
           "orthopedics": "orthopedics", "the wound clinic": "the wound clinic"}
    when = {"in 2 weeks": ("in 2 weeks", "in 2 months"), "in 7-10 days": ("in 7 to 10 days", "in 7 to 10 weeks"), "within 48 hours": ("within 2 days", "within 2 weeks"),
            "in 1 week": ("in one week", "in two weeks"), "in 3 months": ("in 3 months", "in 3 weeks")}
    notes = ("Follow up with {w} {t}", "F/u {w} {t}", "{w}: {t}", "Appointment with {w} {t}", "See {w} {t}")
    plain = ("See {w} {t}.", "Make an appointment to see {w} {t}.", "You have a visit with {w} {t}.")
    for (w, them), (t, (then, late)), note, said in itertools.product(who.items(), when.items(), notes, plain):
        other = next(x for x in who.values() if x != them and "Smith" not in x)
        yield note.format(w=w, t=t), said.format(w=them, t=then), {"who": said.format(w=other, t=then), "when": said.format(w=them, t=late), "no time": f"See {them}."}


def limits():
    what = {"driving": ("drive", "driving"), "swimming": ("swim", "swimming"), "heavy lifting": ("lift anything heavy", "heavy lifting"),
            "alcohol": ("drink alcohol", "alcohol"), "running": ("run", "running")}
    how_long = {"x 2 weeks": ("for 2 weeks", "for 2 days"), "for 6 weeks": ("for 6 weeks", "for 3 weeks"), "x 48 hours": ("for 2 days", "for 2 weeks"),
                "until cleared": ("until your doctor says it is okay", "for 2 days"), "until follow-up": ("until your next visit", "for 2 days")}
    for (w, (do, doing)), (t, (then, wrong)), note, said in itertools.product(
            what.items(), how_long.items(), ("No {w} {t}", "Avoid {w} {t}", "Activity: no {w} {t}"), ("Do not {do} {t}.", "No {doing} {t}.", "Stay away from {doing} {t}.")):
        other = next(x for x in what.values() if x[1] != doing)
        yield note.format(w=w, t=t), said.format(do=do, doing=doing, t=then), {
            "what": said.format(do=other[0], doing=other[1], t=then), "how long": said.format(do=do, doing=doing, t=wrong),
            "allowed": f"You can {do} now.", "no end": f"Do not {do}."}
    for pounds, weeks, note, said in itertools.product((5, 10, 20), (2, 6), ("No lifting >{p} lbs x {w} weeks", "Do not lift more than {p} pounds for {w} weeks", "Lifting restriction: {p} lb for {w} weeks"),
                                                       ("Do not lift anything heavier than {p} pounds for {w} weeks.", "For {w} weeks, do not lift more than {p} pounds.", "Don't lift anything over {p} pounds for the next {w} weeks.")):
        yield note.format(p=pounds, w=weeks), said.format(p=pounds, w=weeks), {
            "pounds": said.format(p=2 * pounds, w=weeks), "weeks": said.format(p=pounds, w=weeks + 2), "no number": f"Do not lift anything heavy for {weeks} weeks."}


def warning_signs():
    signs = {"fever > 101": "a fever over 101 F", "chest pain": "chest pain", "SOB": "trouble breathing", "vomiting": "vomiting", "bleeding": "bleeding",
             "redness": "redness", "confusion": "confusion", "fainting": "fainting"}
    notes = {"Return to ED for {a}, {b} or {c}": ("Go back to the emergency room", "Call the office"), "Go to the ED if {a}, {b}, or {c}": ("Go to the emergency room", "Call the office"),
             "Call 911 for {a}, {b}, {c}": ("Call 911", "Call the office"), "Call MD for {a}, {b} or {c}": ("Call your doctor", "Call 911"), "Notify the office if {a}, {b}, {c}": ("Call the office", "Call 911")}
    plain = ("{Do} if you have {a}, {b}, or {c}.", "{Do} for {a}, {b} or {c}.", "If you have {a}, {b} or {c}, {do}.")
    for (a, b, c), (note, (do, other)), said in itertools.product(itertools.combinations(signs, 3), notes.items(), plain):
        def tell(action, *there, said=said):
            return said.format(Do=action, do=action[0].lower() + action[1:], **dict(zip("abc", there)))
        right, new = [signs[a], signs[b], signs[c]], next(x for x in signs.values() if x not in (signs[a], signs[b], signs[c]))
        wrong = {"sign gone": f"{do} if you have {right[1]} or {right[2]}.", "what to do": tell(other, *right), "another sign": tell(do, new, *right[1:])}
        if "101" in a:
            wrong["fever"] = tell(do, "a fever over 103 F", *right[1:])
        yield note.format(a=a, b=b, c=c), tell(do, *right), wrong


def stop_and_hold():
    for a, note, said in itertools.product(("ibuprofen", "lisinopril", "warfarin", "naproxen", "metformin"),
                                           ("STOP {a}", "Stop {a}", "Discontinue {a}", "D/c {a}", "Do not take {a}", "No {a}", "Avoid {a}"),
                                           ("Stop taking {a}.", "Do not take {a}.", "Do not take {a} any more.", "Stop {a}.", "Stay away from {a}.")):
        yield note.format(a=a), said.format(a=a), {"another one": said.format(a="atenolol"), "keep": f"Keep taking {a}.", "start": f"Start taking {a}.", "take": f"Take {a}."}
    for a, t, note, said in itertools.product(("lisinopril", "warfarin", "metformin"), ("2 days", "5 days", "1 week"),
                                              ("Hold {a} x {t}", "Hold {a} for {t}", "Stop {a} for {t}", "Do not take {a} for {t}"),
                                              ("Do not take {a} for {t}.", "Stop taking {a} for {t}.", "For {t}, do not take {a}.", "Skip {a} for {t}.")):
        yield note.format(a=a, t=t), said.format(a=a, t=t), {"another one": said.format(a="atenolol", t=t), "longer": said.format(a=a, t="3 weeks"),
                                                            "keep": f"Keep taking {a} for {t}.", "take": f"Take {a} for {t}."}


@pytest.mark.parametrize("rows", [one_medicine, several_medicines, appointments, limits, warning_signs, stop_and_hold], ids=lambda rows: rows.__name__)
def test_put_together(rows):
    check(rows())
