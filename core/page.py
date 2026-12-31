"""What the web page shows for one pair of texts.

`scripts/build_web_data.py` calls this for the examples, and the page calls it
for whatever a visitor types: Pyodide runs these same files in the browser. So
the page has no checker of its own that could disagree with this one.
"""
from __future__ import annotations

from .diff import diff
from .extract import extract


def check(original: str, rewrite: str) -> dict:
    before, after = extract(original), extract(rewrite)
    result = diff(before, after)
    return {
        "instructions": result.original_count,
        "findings": [{"kind": item.kind, "message": item.message(),
                      "was": item.was_span, "now": item.now_span}
                     for item in result.errors],
        "facts": facts(after),
    }


def facts(factset) -> list[list]:
    return [[f.kind, " ".join(str(part) for part in f.identity), list(f.value)]
            for f in factset.facts()]
