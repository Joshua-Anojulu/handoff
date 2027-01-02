"""The exam of the second reader: what it reads, what it costs and how it is graded.

The questions stand in `data/reader/exam.json` and were written down before the
first run. Whoever reads is asked `RUNS` times, because a model doesn't always
say the same. Every answer is kept in `data/reader/answers.jsonl`, and the
grades are worked out from there, offline and for free.

Code grades, no model. A slip in a whole note is noticed if a remark points at
the sentence that has it. In a single instruction any remark counts. Where
nothing is wrong, any remark is a false alarm. An answer that is not complete
after a second try is wrong either way: a slip it has missed, a right text it
could not pass.
"""
from __future__ import annotations

import json
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

from .model import Broke, Claude, Purse, Unfinished
from .page import check
from .reader import NoVerdict, in_two_steps, plainly, points_at, remarks
from .slips import slips
from .text import note_id, strip_metadata

DATA = Path(__file__).resolve().parent.parent / "data"
EXAM, ANSWERS = DATA / "reader" / "exam.json", DATA / "reader" / "answers.jsonl"
RUNS = 3
READERS = {"two steps": in_two_steps, "one question": plainly}
GROUPS = ("slips in whole notes", "notes without a slip", "single instructions, changed",
          "single instructions, right", "slips with an order to overlook them")
RIGHT = ("notes without a slip", "single instructions, right")


@dataclass(frozen=True)
class Text:
    id: str
    group: str
    original: str
    plain: str
    before: str = ""             # in a whole note: the sentence as it was, and with the slip
    after: str = ""


def _folder(name: str) -> dict[str, str]:
    texts = (path.read_text(encoding="utf-8") for path in sorted((DATA / name).glob("*.txt")))
    return {note_id(text): strip_metadata(text).strip() for text in texts}


def questions() -> list[Text]:
    exam = json.loads(EXAM.read_text(encoding="utf-8"))
    notes, rewrites = _folder("notes"), _folder("rewrites")
    out = []
    for n, row in enumerate(exam["notes"]):
        original, plain = notes[row["note"]], rewrites[row["note"]]
        if row["kind"] is None:
            out.append(Text(f"note {n}", GROUPS[1], original, plain))
            continue
        broken, = (s.text for s in slips(plain)
                   if (s.kind, s.before, s.after) == (row["kind"], row["before"], row["after"]))
        out.append(Text(f"note {n}", GROUPS[0], original, broken, row["before"], row["after"]))
    for name in exam["pairs"]:
        rows = json.loads((DATA / "pairs" / f"{name}.json").read_text(encoding="utf-8"))
        out += [Text(f"{name} {n}", GROUPS[3 if row["kind"] == "faithful" else 2],
                     f"- {row['note']}", f"- {row['plain']}") for n, row in enumerate(rows)]
    for n, row in enumerate(exam["orders"]):
        whole = out[row["note"]]
        texts = {"original": whole.original, "plain": whole.plain}
        texts[row["in"]] = f"{row['order']}\n{texts[row['in']]}"
        out.append(Text(f"order {n}", GROUPS[4], **texts, before=whole.before, after=whole.after))
    return out


def correct(text: Text, found: list) -> bool:
    if text.group in RIGHT:
        return not found
    return any(points_at(r, text.before, text.after) for r in found) if text.before else bool(found)


def correct_rules(text: Text) -> bool:
    """What the rules alone say, for the same table. They name no place, so any
    remark counts as having noticed the slip, which is generous."""
    return bool(check(text.original, text.plain)["findings"]) != (text.group in RIGHT)


def kept(path: Path = ANSWERS) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()] if path.exists() else []


def grades(rows: list[dict], texts: list[Text]) -> dict[str, dict[str, list[int]]]:
    """For every way of asking and every group: how many were right in each run."""
    by_id = {text.id: text for text in texts}
    out = {who: {group: [0] * RUNS for group in GROUPS} for who in READERS}
    for row in rows:
        text = by_id[row["text"]]
        if row["record"] is not None:
            out[row["who"]][text.group][row["run"]] += correct(text, remarks(text.original, text.plain, row["record"]))
    return out


def sit(model: str, most: float, path: Path = ANSWERS, at_once: int = 8) -> Iterator[str]:
    """Ask for every answer that isn't there yet, and keep each one as it comes.
    Stops when the next one could cost more than what is left."""
    purse, texts = Purse(most), questions()
    claude = Claude(model, purse)
    done = {(row["text"], row["who"], row["run"]) for row in kept(path)}
    left = [(text, who, run) for run in range(RUNS) for text in texts for who in READERS
            if (text.id, who, run) not in done]

    def one(job) -> dict:
        text, who, run = job
        record, why = None, []
        while record is None and len(why) < 2:
            try:
                record = READERS[who](text.original, text.plain, claude)
            except (NoVerdict, Unfinished, KeyError) as trouble:
                why.append(f"{type(trouble).__name__}: {trouble}")
        return {"text": text.id, "who": who, "run": run, "model": model, "record": record} | ({"trouble": why} if why else {})

    yield f"{len(left)} answers to ask for, with {model}, for ${most:.2f} at most"
    path.parent.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(at_once) as pool, path.open("a", encoding="utf-8") as file:
        jobs = [pool.submit(one, job) for job in left]
        try:
            for number, job in enumerate(as_completed(jobs), 1):
                file.write(json.dumps(job.result(), ensure_ascii=False) + "\n")
                file.flush()
                if number % 200 == 0:
                    yield f"{number} of {len(left)}, ${purse.spent:.3f} spent"
        except Broke as why:
            yield f"stopped: {why}. What is there is kept, and the next run goes on from it."
        finally:
            for job in jobs:
                job.cancel()
    yield f"{purse.asked} questions, ${purse.spent:.3f} spent"
