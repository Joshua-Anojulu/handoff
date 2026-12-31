#!/usr/bin/env python3
"""Generate web/data.json: every note, its plain version, and slips to try.

    python scripts/build_web_data.py
    python scripts/build_web_data.py --rewrites FOLDER   other plain versions,
        as kept by `eval.py --save-rewrites FOLDER`

The page is static. The examples are worked out here, and what a visitor types
is checked in the browser by the same Python files (`core/page.py`).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.extract import extract  # noqa: E402
from core.page import check, facts  # noqa: E402
from core.readability import assess  # noqa: E402
from core.slips import slips  # noqa: E402
from core.text import note_id, strip_metadata  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "web" / "data.json"

TITLES = {
    "dka": "Diabetes, two kinds of insulin",
    "pe-doac": "Blood clot in the lung",
    "afib-warfarin": "Irregular heartbeat, a new blood thinner",
    "cabg": "After open heart surgery",
    "chf-exac": "Heart failure",
    "csection": "After a caesarean",
    "tka": "New knee",
    "post-op-chole": "Gallbladder removed",
    "appendectomy": "Appendix removed",
    "concussion": "Concussion",
    "pneumonia": "Pneumonia",
    "copd-exac": "Lung disease, oxygen at home",
    "gi-bleed": "Bleeding stomach ulcer",
    "pyelonephritis": "Kidney infection",
    "cellulitis": "Skin infection",
}

# Which slips the page offers, and how its button is called.
BUTTONS = {
    "a number": "Change a number",
    'a "not"': "Lose a \u201cnot\u201d",
    "how urgent": "Less urgent",
    "which medicine": "Swap a medicine",
    "how often": "Less or more often",
    "who to see": "Wrong clinic",
    "a whole sentence": "Drop a line",
}
EXTRA, MISSED = "Add a line", "One it misses"
INVENTED = "- Drink a glass of cranberry juice every morning.\n"
EACH = 4                      # examples behind one button; clicking again shows the next


def shown(text: str) -> str:
    return strip_metadata(text).strip() + "\n"


def example(original: str, rewrite: str, unbroken: dict, broken: str) -> dict:
    """One slip: where the text changes, and what the checker says about it."""
    start = next((i for i, (a, b) in enumerate(zip(rewrite, broken)) if a != b),
                 min(len(rewrite), len(broken)))
    end = 0
    while end < min(len(rewrite), len(broken)) - start and rewrite[-1 - end] == broken[-1 - end]:
        end += 1
    result = check(original, broken)
    before = {(kind, name): value for kind, name, value in unbroken["facts"]}
    after = {(kind, name): value for kind, name, value in result["facts"]}
    return {
        "at": [start, len(rewrite) - end], "new": broken[start:len(broken) - end],
        "findings": result["findings"],
        "facts": [[*key, value] for key, value in after.items() if before.get(key) != value],
        "gone": [list(key) for key in before if key not in after],
    }


def telling(slip) -> tuple:
    """The slips a reader sees at once come first: a lost "do not", a lost line."""
    return (not slip.before.startswith(("Do not", "No ")) if slip.kind == 'a "not"' else 0,
            slip.kind in ("how often", "part of a sentence"))


def examples(original: str, rewrite: str, unbroken: dict) -> dict[str, list[dict]]:
    known = [finding["message"] for finding in unbroken["findings"]]
    out: dict[str, list[dict]] = {name: [] for name in (*BUTTONS.values(), EXTRA, MISSED)}
    for slip in sorted(slips(rewrite), key=telling):
        row = example(original, rewrite, unbroken, slip.text)
        noticed = any(finding["message"] not in known for finding in row["findings"])
        name = BUTTONS.get(slip.kind) if noticed else MISSED
        if name and len(out[name]) < EACH:
            out[name].append(row)
    bullet = rewrite.rfind("\n- ") + 1
    out[EXTRA].append(example(original, rewrite, unbroken,
                              rewrite[:bullet] + INVENTED + rewrite[bullet:]))
    return {name: rows for name, rows in out.items() if rows}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--rewrites", type=Path, default=ROOT / "data" / "rewrites")
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()

    notes = []
    for name, title in TITLES.items():
        original = shown((ROOT / "data" / "notes" / f"{name}.txt").read_text(encoding="utf-8"))
        rewrite = (args.rewrites / f"{name}.txt").read_text(encoding="utf-8")
        assert note_id(rewrite) == name
        rewrite = shown(rewrite)
        unbroken = check(original, rewrite)
        notes.append({
            "id": name, "title": title, "original": original, "rewrite": rewrite,
            "reading": [[r.grade, r.unexplained_count] for r in (assess(original), assess(rewrite))],
            "read": facts(extract(original)), **unbroken,
            "slips": examples(original, rewrite, unbroken),
        })
    args.out.write_text(json.dumps({"notes": notes}, ensure_ascii=False, separators=(",", ":"))
                        .replace('{"id":', '\n{"id":') + "\n", encoding="utf-8")
    print(f"wrote {args.out} ({args.out.stat().st_size / 1024:.0f} KB, {len(notes)} notes, "
          f"{sum(len(rows) for note in notes for rows in note['slips'].values())} slips)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
