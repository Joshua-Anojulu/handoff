"""What the web page shows for one pair of texts.

`scripts/build_web_data.py` calls this for the examples, and the page calls it
for whatever a visitor types: Pyodide runs these same files in the browser. So
the page has no checker of its own that could disagree with this one.
"""
from __future__ import annotations

from .diff import Discrepancy, diff
from .extract import extract


def check(original: str, rewrite: str) -> dict:
    before, after = extract(original), extract(rewrite)
    result = diff(before, after)
    return {"instructions": result.original_count, "findings": _findings(result.errors),
            "facts": facts(after)}


def facts(factset) -> list[list]:
    return [[f.kind, " ".join(str(part) for part in f.identity), list(f.value)]
            for f in factset.facts()]


def _findings(errors: list[Discrepancy]) -> list[dict]:
    """One remark for each thing that went wrong. "Call right away" turned into
    "call next week" is one slip, however many warning signs stand under it. So
    is a dropped line that took the dose, the schedule and the end with it."""
    groups: dict[tuple, list[Discrepancy]] = {}
    for index, item in enumerate(errors):
        if item.fact_kind == "red_flag" and item.field == "action":
            same = (item.was, item.now)
        elif item.fact_kind == "medication" and item.field and item.now in (None, ""):
            same = item.key
        else:
            same = (index,)
        groups.setdefault(same, []).append(item)
    out = []
    for items in groups.values():
        first, message = items[0], items[0].message()
        if len(items) > 1 and first.fact_kind == "medication":
            lost = [item.what() for item in items]
            if (first.field, items[1].field) == ("dose", "unit"):
                lost[:2] = [f"the dose ({first.values[0]} {items[1].was})"]
            message = f"For {first.identity[0]}, {_all(lost)} {'are' if lost[1:] else 'is'} gone."
        elif len(items) > 1:
            names = [f'"{item.identity[0]}"' for item in items]
            message = message.replace(f"the warning sign {names[0]}", "the warning signs " + _all(names))
        out.append({"kind": first.kind, "message": message, "count": len({item.key for item in items}),
                    "values": first.values,
                    "was": list(dict.fromkeys(i.was_span for i in items if i.was_span)),
                    "now": list(dict.fromkeys(i.now_span for i in items if i.now_span))})
    return out


def _all(names: list[str]) -> str:
    return " and ".join(filter(None, (", ".join(names[:-1]), names[-1])))
