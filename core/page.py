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
    "call next week" is one slip, however many warning signs stand under it."""
    groups: dict[tuple, list[Discrepancy]] = {}
    for index, item in enumerate(errors):
        same = item.fact_kind == "red_flag" and item.field == "action"
        groups.setdefault((item.was, item.now) if same else (index,), []).append(item)
    out = []
    for items in groups.values():
        first, message = items[0], items[0].message()
        if len(items) > 1:
            names = [f'"{item.identity[0]}"' for item in items]
            message = message.replace(f"the warning sign {names[0]}", "the warning signs "
                                      + ", ".join(names[:-1]) + f" and {names[-1]}")
        out.append({"kind": first.kind, "message": message, "count": len(items),
                    "values": first.values,
                    "was": list(dict.fromkeys(i.was_span for i in items if i.was_span)),
                    "now": list(dict.fromkeys(i.now_span for i in items if i.now_span))})
    return out
