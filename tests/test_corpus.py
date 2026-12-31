"""The claims the README makes about the whole corpus, as tests.

The other two test files check single behaviours on short strings. These check
the numbers a reader is asked to believe, on the real notes, so that a change
that quietly breaks one of them fails here rather than in the README.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.diff import diff                              # noqa: E402
from core.extract import extract                        # noqa: E402
from core.loop import run                               # noqa: E402
from core.mutate import mutations_for                   # noqa: E402
from core.simplify import GlossarySimplifier, LossySimplifier  # noqa: E402
from core.text import note_id, strip_metadata           # noqa: E402

NOTES = ROOT / "data" / "notes"


def load_notes() -> list[tuple[str, str]]:
    out = []
    for path in sorted(NOTES.glob("*.txt")):
        text = path.read_text(encoding="utf-8")
        out.append((note_id(text) or path.stem, text))
    return out


CORPUS = load_notes()


def test_corpus_is_fifteen_notes_and_all_of_them_say_they_are_synthetic():
    assert len(CORPUS) == 15
    for _, text in CORPUS:
        header = text.splitlines()[1]
        assert header.startswith("# synthetic."), header


@pytest.mark.parametrize("nid,text", CORPUS, ids=[n for n, _ in CORPUS])
def test_every_injected_error_is_detected_and_nothing_else_is(nid, text):
    """The sensitivity study, per note.

    Both halves matter. A detector that reports everything finds every
    mutation and is useless, so the second assertion is the one that stops
    the first from being gamed.
    """
    base = extract(text)
    cases = mutations_for(nid, text)
    assert cases, f"{nid} produced no mutations"
    for mutation in cases:
        result = diff(base, extract(mutation.text))
        assert any(mutation.expectation.matches(item) for item in result.errors), (
            f"{nid} {mutation.name}: {mutation.detail} was not detected")
        extra = mutation.unexpected(result.errors)
        assert not extra, (
            f"{nid} {mutation.name}: reported {[i.message() for i in extra]} "
            f"which the mutation did not plant")


def test_the_whole_corpus_produces_two_hundred_and_four_mutations():
    """The README reports 204 cases. If this number moves the README is stale."""
    total = sum(len(mutations_for(nid, text)) for nid, text in CORPUS)
    assert total == 204


@pytest.mark.parametrize("nid,text", CORPUS, ids=[n for n, _ in CORPUS])
def test_the_offline_baseline_loses_nothing(nid, text):
    outcome = run(text, GlossarySimplifier(), note_id=nid)
    assert outcome.converged, outcome.summary()
    assert outcome.best.result.fidelity == 1.0


@pytest.mark.parametrize("nid,text", CORPUS, ids=[n for n, _ in CORPUS])
def test_the_loop_catches_and_repairs_an_injected_error(nid, text):
    """Section 3 of the README: one round catches it, the next one fixes it."""
    first = run(text, LossySimplifier(), note_id=nid, max_rounds=1)
    assert first.needs_review, f"{nid}: round 1 lost nothing, so there is nothing to repair"
    assert first.best.result.corruptions

    repaired = run(text, LossySimplifier(), note_id=nid)
    assert repaired.converged, repaired.summary()
    assert len(repaired.rounds) == 2


@pytest.mark.parametrize("nid,text", CORPUS, ids=[n for n, _ in CORPUS])
def test_simplifying_lowers_the_reading_grade_and_the_jargon_count(nid, text):
    outcome = run(text, GlossarySimplifier(), note_id=nid)
    assert outcome.grade_drop > 0, outcome.summary()
    assert outcome.jargon_drop > 0, outcome.summary()


def test_the_rewrite_never_keeps_the_note_metadata():
    """The `# note:` header is not part of the instructions and must not be scored."""
    for nid, text in CORPUS:
        outcome = run(text, GlossarySimplifier(), note_id=nid)
        assert "# note:" not in strip_metadata(outcome.best.text)


def test_the_vocabulary_invariant_holds():
    """scripts/check_vocab.py, run here so the invariant is part of the suite.

    A glossary substitution that changes what the extractor reads makes the
    fidelity score report a loss that did not happen. That bug has shipped
    three times by hand, which is why it is checked mechanically.
    """
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "check_vocab.py")],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout + done.stderr


def test_the_evaluation_runs_end_to_end_without_a_key(tmp_path):
    """Everything in the README comes from this command, so it has to run."""
    out = tmp_path / "results.json"
    done = subprocess.run([sys.executable, str(ROOT / "eval.py"), "--json", str(out)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stdout[-2000:] + done.stderr[-2000:]
    assert out.exists()
