#!/usr/bin/env python3
"""Every result in the README, measured.

    python eval.py                      all studies, offline, no key needed
    python eval.py --study slips        one study
    python eval.py --study slips --only-fda-names
                                        the same without the names I added myself
    python eval.py --json results.json  machine-readable

The studies, in the order that matters:

`slips`        breaks the notes everywhere they can be broken, one change at a
               time, without asking the checker what it can read. This is the
               test it can fail.
`pairs`        compares single orders with plain versions of them, faithful ones
               and ones with one thing wrong, by a writer who had not seen the
               checker. --study pairs lists what it gets wrong on those I worked
               with, and only counts on those kept aside.
`sensitivity`  breaks only what the checker has read, and knows for each break
               which complaint is right. This is the test it must not fail.
`extraction`   compares what the checker reads with labels made by somebody
               who had not seen it.
`loop`         runs rewrite, check and repair over all notes.
`reading`      measures how hard the texts are, and shows when a word is rare.
`reader`       grades the second reader, a small model that reads along, from the
               answers it gave. `--ask claude-haiku-5-5 --most 1` asks for those
               that are missing, which needs a key and costs money.

`--simplifier` chooses who rewrites in the loop: `lossy` (a substitution table
that makes one mistake in every first draft), `glossary` (the same without the
mistake), `recorded` (fifteen rewrites from data/rewrites) or `claude` (the API,
needs a key and costs money).
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import date
from pathlib import Path

from core import vocab

if "--only-fda-names" in sys.argv:      # before the other modules read the lists
    vocab.DRUGS, vocab.DISCHARGE_DRUGS, vocab.BRAND_TO_GENERIC = vocab.FDA_DRUGS, frozenset(), {}

from core import exam
from core.diff import DiffResult, aggregate, diff
from core.extract import assign_ordinals, extract
from core.loop import LoopResult, run
from core.model import PRICES
from core.mutate import MUTATION_NAMES, mutations_for
from core.readability import HAVE_WORDFREQ, assess, threshold_report
from core.schema import FactSet
from core.simplify import DEFAULT_MODEL, SIMPLIFIERS, GlossarySimplifier, RecordedSimplifier
from core.slips import KIND_NAMES, slips
from core.text import note_id, strip_metadata

DATA = Path(__file__).resolve().parent / "data"
NOTES, REWRITES, LETTERS = DATA / "notes", DATA / "rewrites", DATA / "letters"
GOLD, RESULTS, PAIRS = DATA / "gold", DATA / "results", DATA / "pairs"

Texts = list[tuple[str, str]]


def load(folder: Path = NOTES) -> Texts:
    texts = ((path, path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.txt")))
    return [(note_id(text) or path.stem, text) for path, text in texts]


def title(text: str) -> None:
    print(f"\n{text}\n{'=' * len(text)}")


def share(part: int, whole: int) -> str:
    return f"{100 * part / whole:.1f}%" if whole else "-"


# ---------------------------------------------------------------------------
# slips the checker did not choose

def score_slips(notes: Texts, texts: Texts) -> dict:
    """Make every slip that fits in `texts`, one at a time, and count how many
    the checker notices when it compares each with its original note.

    A slip is noticed if it brings a complaint that was not there without it.
    Complaints about the unbroken text are counted apart: they are false alarms.
    """
    noticed, made = Counter(), Counter()
    alarms = instructions = 0
    originals = {name: extract(note) for name, note in notes}
    for name, text in texts:
        original = originals[name]
        unbroken = diff(original, extract(text))
        before = {item.message() for item in unbroken.errors}
        instructions += unbroken.original_count
        alarms += len(unbroken.errors)
        for slip in slips(text):
            made[slip.kind] += 1
            after = diff(original, extract(slip.text)).errors
            noticed[slip.kind] += any(item.message() not in before for item in after)
    return {"instructions": instructions, "complaints_without_a_slip": alarms,
            "slips": sum(made.values()), "noticed": sum(noticed.values()),
            "by_kind": {kind: [noticed[kind], made[kind]] for kind in KIND_NAMES}}


def study_slips(notes: Texts) -> dict:
    now = {"notes": score_slips(notes, notes), "rewrites": score_slips(notes, load(REWRITES)),
           "letters": score_slips(notes, load(LETTERS))}
    # What the checker missed on the first eight notes was used to improve it.
    # The results on the other seven stayed unread until that was finished.
    first, held_out, letters = (json.loads((RESULTS / f"{name}.json").read_text())
                                for name in ("first_run", "held_out_run", "letters_run"))

    title("SLIPS THE CHECKER DID NOT CHOOSE")
    print("One change at a time, everywhere in the text where it fits. The checker is")
    print("not asked what it can read, so this is a test it can fail.\n")
    print("  notes     the fifteen notes in hospital wording")
    print("  rewrites  the same notes in plain English, in the form the prompt asks for")
    print("  letters   seven of them as letters, in words chosen to be different\n")
    print(f"{'noticed today':<22}{'notes':>14}{'rewrites':>14}{'letters':>14}")
    for kind in (*KIND_NAMES, None):
        cells = []
        for row in now.values():
            hit, total = row["by_kind"][kind] if kind else (row["noticed"], row["slips"])
            cells.append(f"{hit}/{total}" if total else "-")
        print(f"{kind or 'ALL':<22}" + "".join(f"{cell:>14}" for cell in cells))
    print(f"{'':<22}" + "".join(f"{share(r['noticed'], r['slips']):>14}" for r in now.values()))
    print(f"{'false alarms':<22}" + "".join(
        f"{r['complaints_without_a_slip']:>14}" for r in now.values()))

    print("\nHow it got there (kept in data/results, because the old code is gone):")
    print(f"{'':<40}{'noticed':>22}{'false alarms':>14}")
    for label, row in (
            ("notes, before anything was fixed", first["notes"]["all"]),
            ("  seven held out while fixing, before", first["notes"]["held_out"]),
            ("  the same seven, after", held_out["notes"]["held_out"]),
            ("rewrites, before anything was fixed", first["rewrites"]["all"]),
            ("  eight used for fixing, before", first["rewrites"]["tuned_on"]),
            ("  the same eight, after", held_out["rewrites"]["tuned_on"]),
            ("  seven held out while fixing, before", first["rewrites"]["held_out"]),
            ("  the same seven, after", held_out["rewrites"]["held_out"]),
            ("letters, written after it was finished", letters["letters"])):
        print(f"{label:<40}{row['noticed']:>8} of {row['slips']:<5}"
              f"{share(row['noticed'], row['slips']):>6}"
              f"{row['complaints_without_a_slip']:>8} of {row['instructions']}")
    print("\nToday's checker was improved on all fifteen rewrites, so no false alarm on them")
    print("proves nothing. The held-out rows and the letters say what to expect on new words.")
    return now


# ---------------------------------------------------------------------------
# single orders, in the words of somebody who had not seen the checker

def score_pairs(rows: list[dict]) -> tuple[dict, list[str]]:
    count, wrong = Counter(), []
    for row in rows:
        said = [item.message() for item in diff(extract(f"- {row['note']}"), extract(f"- {row['plain']}")).errors]
        faithful = row["kind"] == "faithful"
        count["faithful" if faithful else "changed"] += 1
        count["complained_about" if faithful else "noticed"] += bool(said)
        if bool(said) == faithful:
            wrong.append("\n".join(["", f"  {row['note']}", f"  {row['plain']}",
                                    *([f"    {message}" for message in said] or [f"    missed: {row['what']}"])]))
    return dict(count), wrong


def study_pairs(details: bool) -> dict:
    title("ORDERS IN THE WORDS OF SOMEBODY WHO HAD NOT SEEN THE CHECKER")
    print("One line of a note and a plain version of it. Some of the plain versions are")
    print("right, and a complaint about one of those is a false alarm. In the others one")
    print("thing is wrong. The first run on a set counts, before anybody had read it.\n")

    def line(label: str, row: dict) -> None:
        print(f"{label:<64}{row['complained_about']:>5} of {row['faithful']:<4}{row['noticed']:>9} of {row['changed']}")

    runs = json.loads((RESULTS / "pairs_runs.json").read_text(encoding="utf-8"))
    out = {}
    print(f"{'':<64}{'false alarms':>12}{'noticed':>16}")
    print("Kept aside, and never used to change the checker:")
    for run in runs["kept_aside"]:
        out[run["name"]], _ = score_pairs(json.loads((PAIRS / f"{run['name']}.json").read_text(encoding="utf-8")))
        line(f"  {run['label']}", run["first"])
        if out[run["name"]] != run["first"]:
            line("    the same, today", out[run["name"]])
    print("Those I worked with, in the order in which they came:")
    for run in runs["worked_on"]:
        line(f"  {run['label']}, first run", run["first"])
    rows = json.loads((PAIRS / "worked_on.json").read_text(encoding="utf-8"))
    out["worked_on"], listed = score_pairs(rows)
    line(f"  all {len(rows):,}, today", out["worked_on"])
    if details:
        print(f"\nWhat it still gets wrong on the pairs I worked with ({len(listed)}):")
        print("\n".join(listed))
    return out


# ---------------------------------------------------------------------------
# errors planted where the checker looks

def study_sensitivity(notes: Texts) -> dict:
    found, total, extra = Counter(), Counter(), Counter()
    problems: list[str] = []
    for name, text in notes:
        base = extract(text)
        for mutation in mutations_for(name, text):
            total[mutation.name] += 1
            errors = diff(base, extract(mutation.text)).errors
            hit = any(mutation.expectation.matches(item) for item in errors)
            others = mutation.unexpected(errors)
            found[mutation.name] += hit
            extra[mutation.name] += len(others)
            if not hit:
                problems.append(f"  {name}: {mutation.detail}: no {mutation.expectation.describe()}")
            problems += [f"  {name}: {mutation.detail}: also {item.message()}" for item in others]

    title("ERRORS PLANTED WHERE THE CHECKER LOOKS")
    print("Twelve kinds, each aimed at a fact the checker has read, so the right")
    print("complaint is known in advance. 'extra' is anything else it said.\n")
    print(f"{'error':<28}{'cases':>7}{'found':>7}{'extra':>7}")
    for name in MUTATION_NAMES:
        print(f"{name:<28}{total[name]:>7}{found[name]:>7}{extra[name]:>7}")
    cases, hits, extras = (sum(c.values()) for c in (total, found, extra))
    print(f"{'ALL':<28}{cases:>7}{hits:>7}{extras:>7}")
    print("\n".join(problems))
    print("Anything below 100% here is a bug. 100% is not an achievement: an instruction")
    print("the checker cannot read is never picked. The slips above are the real test.")
    return {"cases": cases, "found": hits, "unexpected": extras,
            "mutations": [{"mutation": name, "cases": total[name], "found": found[name],
                           "unexpected": extra[name]} for name in MUTATION_NAMES]}


# ---------------------------------------------------------------------------
# reading accuracy

def _labels(payload: dict) -> FactSet:
    """The labels as facts, with appointments numbered the way `extract` does."""
    rows = {family: [{k: v for k, v in row.items() if k not in ("comment", "span", "ordinal")}
                     for row in payload.get(family, [])]
            for family in ("medications", "red_flags", "restrictions")}
    facts = FactSet.from_dict(rows)
    facts.follow_ups = assign_ordinals(
        [(row["who"], row.get("within_days"), "", "") for row in payload.get("follow_ups", [])])
    return facts


def _f1(both: int, only_ours: int, only_labels: int) -> float:
    return 2 * both / (2 * both + only_ours + only_labels) if both else 0.0


def study_extraction(notes: Texts, path: Path, label: str, details: bool) -> dict:
    labels = json.loads(path.read_text(encoding="utf-8"))
    count: dict[str, Counter] = {}
    differences: list[str] = []
    homeless: list[str] = []
    for name, text in notes:
        homeless += [f"  {name}: {item}" for item in labels[name].get("unclassifiable", [])]
        want, got = _labels(labels[name]).by_key(), extract(text).by_key()
        for key in sorted(set(want) | set(got), key=repr):
            family = count.setdefault(key[0], Counter())
            what = f"  {name:<15}{key[0]}: {' '.join(str(part) for part in key[1])}"
            if key not in got:
                family["only_labels"] += 1
                differences.append(f"{what}\n{'':<19}only in the labels")
            elif key not in want:
                family["only_ours"] += 1
                differences.append(f"{what}\n{'':<19}only read by the checker")
            else:
                family["both"] += 1
                family["equal"] += want[key].value == got[key].value
                if want[key].value != got[key].value:
                    differences.append(f"{what}\n{'':<19}labels  {want[key].value}"
                                       f"\n{'':<19}checker {got[key].value}")
    count["ALL"] = sum(count.values(), Counter())

    title(f"READING ACCURACY, {label}")
    print(f"{'family':<14}{'labelled':>9}{'read':>7}{'F1':>8}{'same value':>13}")
    rows = {}
    for family in (*sorted(set(count) - {"ALL"}), "ALL"):
        c = count[family]
        f1, equal = _f1(c["both"], c["only_ours"], c["only_labels"]), c["equal"] / c["both"]
        rows[family] = {"f1": round(f1, 6), "same_value": round(equal, 6), **c}
        print(f"{family:<14}{c['both'] + c['only_labels']:>9}{c['both'] + c['only_ours']:>7}"
              f"{f1:>8.3f}{equal:>13.3f}")
    if details:
        print(f"\nEvery difference ({len(differences)}):")
        print("\n".join(differences))
        print(f"\nInstructions that fit none of the four families ({len(homeless)}). Only the")
        print("second reading, line by line, looks after these:")
        print("\n".join(homeless))
    else:
        print(f"{len(differences)} differences and {len(homeless)} instructions without a family. "
              "--study extraction lists them.")
    return {"families": rows, "without_a_family": homeless}


# ---------------------------------------------------------------------------
# the loop

def study_loop(notes: Texts, simplifier, target_grade: float,
               max_rounds: int) -> tuple[dict, list[LoopResult]]:
    title(f"REWRITE, CHECK, REPAIR (rewriter: {simplifier.name}, at most {max_rounds} rounds)")
    print(f"{'note':<17}{'told':>5}{'first draft':>13}{'at the end':>12}{'rounds':>8}"
          f"{'grade':>14}{'rare words':>13}")
    outcomes, rows = [], []
    for name, text in notes:
        outcome = run(text, simplifier, note_id=name, target_grade=target_grade,
                      max_rounds=max_rounds)
        outcomes.append(outcome)
        first, best = outcome.rounds[0], outcome.best
        before, after = outcome.original_readability, best.readability
        print(f"{name:<17}{best.result.original_count:>5}"
              f"{_errors(first.result):>13}{_errors(best.result):>12}{len(outcome.rounds):>8}"
              f"{before.grade:>8.1f} -> {after.grade:<4.1f}"
              f"{before.unexplained_count:>6} -> {after.unexplained_count:<3}"
              + ("" if outcome.converged else "  NEEDS REVIEW"))
        rows.append({"note": name, "instructions": best.result.original_count,
                     "rounds": len(outcome.rounds), "converged": outcome.converged,
                     "first_draft": round(first.result.fidelity, 4),
                     "at_the_end": round(best.result.fidelity, 4),
                     "grade_before": before.grade, "grade_after": after.grade,
                     "rare_before": before.unexplained_count,
                     "rare_after": after.unexplained_count})

    first = aggregate([o.rounds[0].result for o in outcomes])
    best = aggregate([o.best.result for o in outcomes])
    grades = [round(sum(r[key] for r in rows) / len(rows), 2)
              for key in ("grade_before", "grade_after")]
    rare = [sum(r[key] for r in rows) for key in ("rare_before", "rare_after")]
    print(f"\n{'':<24}{'first draft':>12}{'at the end':>12}")
    for label, key in (("fidelity", "pooled_fidelity"), ("notes without an error", "clean_notes"),
                       ("dropped", "omissions"), ("changed", "corruptions"),
                       ("invented", "fabrications")):
        print(f"{label:<24}{first[key]:>12}{best[key]:>12}")
    print(f"\nreading grade {grades[0]} -> {grades[1]}, unexplained rare words {rare[0]} -> {rare[1]}")
    print(_REMARKS.get(simplifier.name, ""))
    return {"simplifier": simplifier.name, "first_draft": first, "at_the_end": best,
            "grade": grades, "rare_words": rare, "rows": rows}, outcomes


def _errors(result: DiffResult) -> str:
    n = len(result.errors)
    return "ok" if not n else f"{n} error{'s' if n > 1 else ''}"


_REMARKS = {
    "glossary": "A substitution table cannot restructure a sentence, so it loses nothing and\n"
                "gains little. It is the control, and there is nothing here to repair.",
    "lossy": "The table again, with one dose halved in every first draft on purpose.",
    "recorded": "The checker was improved on these fifteen rewrites, so a perfect score says\n"
                "nothing about it. What they show is how far plain writing brings the grade down.",
}


# ---------------------------------------------------------------------------
# how hard a text is

def study_reading(notes: Texts) -> dict:
    versions = {"hospital": [text for _, text in notes],
                "words swapped from a table": [GlossarySimplifier().simplify(text)
                                               for _, text in notes],
                "free rewrite": [text for _, text in load(REWRITES)]}
    title("HOW HARD THE TEXTS ARE")
    print(f"{'':<30}{'school grade':>14}{'rare words left unexplained':>30}")
    out = {}
    for name, texts in versions.items():
        read = [assess(text) for text in texts]
        out[name] = {"grade": round(sum(r.grade for r in read) / len(read), 2),
                     "rare": sum(r.unexplained_count for r in read)}
        print(f"{name:<30}{out[name]['grade']:>14}{out[name]['rare']:>30}")
    print("\n" + threshold_report())
    return out


# ---------------------------------------------------------------------------
# a model as second reader

def study_reader(ask: str | None, most: float) -> dict:
    title("A SMALL MODEL AS SECOND READER")
    if ask:
        for line in exam.sit(ask, most):
            print(line, flush=True)
    texts, rows = exam.questions(), exam.kept()
    there = Counter((row["who"], row["run"]) for row in rows)
    whole = [run for run in range(exam.RUNS) if all(there[who, run] == len(texts) for who in exam.READERS)]
    sizes = Counter(text.group for text in texts)
    rules = Counter(text.group for text in texts if exam.correct_rules(text))
    got = exam.grades(rows, texts)
    print("How many of each kind it judges right. The rules are core/diff.py, the same every time.")
    print("'two steps' and 'one question' are two ways of asking the model in core/reader.py.")
    print(f"{'complete runs: ' + str(len(whole)) + ' of ' + str(exam.RUNS) if rows else 'The model has not been asked yet.'}\n")
    print(f"{'':<38}{'of':>5}{'rules':>8}" + "".join(f"{who:>18}" for who in exam.READERS))
    for group in exam.GROUPS:
        cells = [" ".join(str(got[who][group][run]) for run in whole) or "-" for who in exam.READERS]
        print(f"{group:<38}{sizes[group]:>5}{rules[group]:>8}" + "".join(f"{cell:>18}" for cell in cells))
    lost = Counter(row["who"] for row in rows if row["record"] is None)
    if rows:
        print(f"\nanswers that were not complete after a second try: {dict(lost) or 'none'}")
        print(f"asked: {', '.join(sorted({row['model'] for row in rows}))}")
    return {"texts": dict(sizes), "rules": dict(rules), "complete_runs": len(whole),
            "right": {who: {group: [got[who][group][run] for run in whole] for group in exam.GROUPS} for who in exam.READERS}}


def save_rewrites(outcomes: list[LoopResult], folder: Path, writer: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for outcome in outcomes:
        for draft in outcome.rounds:
            number = f".{draft.index}" if draft.index > 1 else ""
            (folder / f"{outcome.note_id}{number}.txt").write_text(
                f"# note: {outcome.note_id}\n# written by {writer}, {date.today()}, "
                f"draft {draft.index}\n{strip_metadata(draft.text).strip()}\n", encoding="utf-8")
    print(f"saved every draft in {folder}. Replay them with "
          f"--simplifier recorded --rewrites {folder}")


# ---------------------------------------------------------------------------

STUDIES = ("slips", "pairs", "sensitivity", "extraction", "loop", "reading", "reader")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--study", choices=("all", *STUDIES), default="all")
    parser.add_argument("--simplifier", choices=tuple(SIMPLIFIERS), default="lossy")
    parser.add_argument("--rewrites", type=Path, default=REWRITES,
                        help="folder for --simplifier recorded (default: data/rewrites)")
    parser.add_argument("--save-rewrites", type=Path, metavar="FOLDER",
                        help="keep every draft of the loop, to be replayed later")
    parser.add_argument("--target-grade", type=float, default=6.0)
    parser.add_argument("--max-rounds", type=int, default=3)
    parser.add_argument("--model", default=DEFAULT_MODEL,
                        help="for --simplifier claude (default: %(default)s)")
    parser.add_argument("--effort", choices=("low", "medium", "high", "xhigh", "max"),
                        help="for --simplifier claude; the model's default if left out")
    parser.add_argument("--ask", choices=tuple(PRICES),
                        help="for --study reader: ask this model for the answers that are missing")
    parser.add_argument("--most", type=float, default=1.0,
                        help="dollars that --ask may spend (default: %(default)s)")
    parser.add_argument("--only-fda-names", action="store_true",
                        help="take away the medicines on the list made by hand, and the brands")
    parser.add_argument("--json", type=Path, help="write the results here too")
    args = parser.parse_args(argv)

    notes = load()
    if not HAVE_WORDFREQ:
        print("wordfreq is not installed, so every count of rare words will be 0. "
              "pip install -r requirements.txt", file=sys.stderr)
    try:                    # first, so that a missing key shows before anything runs
        if args.simplifier == "claude":
            simplifier = SIMPLIFIERS["claude"](model=args.model, effort=args.effort)
        elif args.simplifier == "recorded":
            simplifier = RecordedSimplifier.from_folder(args.rewrites)
            if args.rewrites != REWRITES:
                simplifier.name = f"recorded in {args.rewrites}"
        else:
            simplifier = SIMPLIFIERS[args.simplifier]()
    except (RuntimeError, FileNotFoundError) as problem:
        parser.error(str(problem))

    out: dict = {"notes": len(notes)}
    chosen = STUDIES if args.study == "all" else (args.study,)
    if "slips" in chosen:
        out["slips"] = study_slips(notes)
    if "pairs" in chosen:
        out["pairs"] = study_pairs(details=args.study == "pairs")
    if "sensitivity" in chosen:
        out["sensitivity"] = study_sensitivity(notes)
    if "extraction" in chosen:
        # The first round is the independent one. The second was labelled after
        # the findings of the first had changed the families.
        for number, name in ((1, "gold.json"), (2, "gold.v2.json")):
            out[f"extraction_{number}"] = study_extraction(
                notes, GOLD / name, f"round {number} of the labels",
                details=args.study == "extraction")
    if "loop" in chosen:
        out["loop"], outcomes = study_loop(notes, simplifier, args.target_grade, args.max_rounds)
        if args.save_rewrites:
            save_rewrites(outcomes, args.save_rewrites, simplifier.name)
    if "reading" in chosen:
        out["reading"] = study_reading(notes)
    if "reader" in chosen:
        out["reader"] = study_reader(args.ask, args.most)

    if args.json:
        args.json.write_text(json.dumps(out, indent=2), encoding="utf-8")
        print(f"\nwrote {args.json}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
