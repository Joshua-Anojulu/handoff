"""The results in the README are measured here, so they can't go stale."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from core.diff import diff  # noqa: E402
from core.extract import extract  # noqa: E402
from core.vocab import BRAND_TO_GENERIC, DRUGS, FDA_DRUGS  # noqa: E402
from eval import main  # noqa: E402

README = (ROOT / "README.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def measured(tmp_path_factory):
    """Everything `python eval.py` measures, from one real run."""
    out = tmp_path_factory.mktemp("results") / "results.json"
    assert main(["--json", str(out)]) == 0
    return json.loads(out.read_text())


def stored(name: str) -> dict:
    return json.loads((ROOT / "data" / "results" / f"{name}.json").read_text())


def says(*sentences: str) -> None:
    missing = [sentence for sentence in sentences if sentence not in README]
    assert not missing, f"the README does not say {missing}"


def of(row: dict) -> str:
    return f"{row['noticed']:,} of {row['slips']:,}"


def complaints(note: str, plain: str) -> list:
    return diff(extract(f"- {note}"), extract(f"- {plain}")).errors


def test_the_headline(measured):
    notes = measured["slips"]["notes"]
    first = stored("first_run")["notes"]["all"]
    says(f"in {notes['slips']:,} ways",
         f"notices {notes['noticed']:,} of them, {round(100 * notes['noticed'] / notes['slips'])}%",
         f"first ran this test it was {round(100 * first['noticed'] / first['slips'])}%",
         "1,140 ways")


def test_the_instructions_kept_aside(measured):
    """The first run on them counts. Today's may not be worse, or the page says too little."""
    runs, today = stored("pairs_runs"), measured["pairs"]
    for run in runs["kept_aside"]:
        before, first, now = run["before"], run["first"], today[run["name"]]
        says(f"| {run['label']} | {before['noticed']} of {before['changed']} | **{first['noticed']} of {first['changed']}** "
             f"| {before['complained_about']} of {before['faithful']} | **{first['complained_about']} of {first['faithful']}** |")
        assert now["noticed"] >= first["noticed"] and now["complained_about"] <= first["complained_about"]
    one, two, three = (run["first"] for run in runs["kept_aside"])
    says(f"In the first two sets it noticed {one['noticed'] + two['noticed']} of {one['changed'] + two['changed']} mistakes",
         f"there it noticed {three['noticed']} of {three['changed']}",
         f"about {one['complained_about'] + two['complained_about']} of {one['faithful'] + two['faithful']} correct versions in the first two sets, "
         f"and about {three['complained_about']} of {three['faithful']} in the third")
    worked, kinds = today["worked_on"], runs["worked_on"][-1]
    assert "another kind of fact" in kinds["label"]
    says(f"I had worked with {worked['faithful'] + worked['changed']:,} other pairs, and {kinds['first']['changed']} instructions among them",
         f"It noticed {kinds['first']['noticed']} of those {kinds['first']['changed']} mistakes",
         f"On the {worked['faithful'] + worked['changed']:,} it notices {worked['noticed']} of {worked['changed']} mistakes today "
         f"and still complains about {worked['complained_about']} of {worked['faithful']} correct ones")


@pytest.mark.parametrize("quote,part", [
    ('"windows shut" became "open the windows"', "open the windows while you connect"),
    ("a level scoop of baby formula became a heaped one", "add 1 heaped scoop"),
    ("a pillow under the sore heels instead of the calves", "right under the heels"),
])
def test_what_got_past_it(quote, part):
    says(quote)
    rows = json.loads((ROOT / "data" / "pairs" / "kept_aside_3.json").read_text(encoding="utf-8"))
    (row,) = [row for row in rows if row["kind"] == "changed" and part in row["plain"]]
    assert complaints(row["note"], row["plain"]) == []


def test_the_table_of_slips(measured):
    first, now = stored("first_run"), measured["slips"]
    for name, label in (("notes", "notes in hospital wording"),
                        ("rewrites", "the same in plain English")):
        before, today = first[name]["all"], now[name]
        says(f"| {label} | {of(before)} | **{of(today)}** | "
             f"{before['complaints_without_a_slip']} | {today['complaints_without_a_slip']} |")


def test_the_table_of_the_notes_kept_aside():
    first, after = stored("first_run"), stored("held_out_run")
    alarms = "complaints_without_a_slip"
    notes = [run["notes"]["held_out"] for run in (first, after)]
    plain = [run["rewrites"]["held_out"] for run in (first, after)]
    says(f"| in hospital wording | {of(notes[0])} | **{of(notes[1])}** | 0 | 0 |",
         f"| in plain English | {of(plain[0])} | **{of(plain[1])}** | "
         f"{plain[0][alarms]} | **{plain[1][alarms]}** |",
         f"went from {first['rewrites']['tuned_on'][alarms]} to "
         f"{after['rewrites']['tuned_on'][alarms]}",
         f"went from {plain[0][alarms]} to {plain[1][alarms]}")


def test_the_letters(measured):
    first = stored("letters_run")["letters"]
    says(f"{first['complaints_without_a_slip']} complaints about {first['instructions']} instructions",
         f"today {measured['slips']['letters']['complaints_without_a_slip']} are left")


def test_the_older_test_and_the_labels(measured):
    known = measured["sensitivity"]
    assert (known["found"], known["unexpected"]) == (known["cases"], 0)
    says(f"{known['found']} of {known['cases']}")
    for number in (1, 2):
        row = measured[f"extraction_{number}"]["families"]["ALL"]
        says(f"| labels, round {number} | {row['f1']:.3f} | {row['same_value']:.3f} |")


def test_the_reading_level(measured):
    rows = measured["reading"].values()
    says("| school grade (Flesch-Kincaid) | " + " | ".join(f"{r['grade']:.2f}" for r in rows) + " |",
         "| rare words left unexplained | " + " | ".join(str(r["rare"]) for r in rows) + " |")


def test_the_loop(measured):
    rows = measured["loop"]["rows"]
    assert measured["loop"]["simplifier"] == "lossy"
    assert all(row["first_draft"] < 1 and row["at_the_end"] == 1 and row["rounds"] == 2 for row in rows)
    says("all fifteen were caught in the first round and right in the second",
         f"{measured['loop']['rare_words'][1]} rare words are left instead of "
         f"{measured['reading']['words swapped from a table']['rare']}")


@pytest.mark.parametrize("quote,note,rewrite", [
    ('"Keep the cast dry by soaking it in water" is fine with it',
     "- Keep the cast dry.", "- Keep the cast dry by soaking it in water."),
    ('"and wrap them in plastic afterward"',
     "- Triamcinolone 0.1% cream to both elbows BID for 14 days.",
     "- Rub triamcinolone 0.1% cream on both elbows twice a day for 14 days, and wrap them in plastic afterward."),
    ('"Report any tendon pain immediately and discontinue the drug" may lose its second half',
     "- Report any tendon pain immediately and discontinue the drug.",
     "- Report any tendon pain immediately."),
    ('"Do not smoke" can disappear as long as "do not let anyone smoke near the oxygen" stays',
     "- Do not smoke, and do not let anyone smoke near the oxygen.",
     "- Do not let anyone smoke near the oxygen."),
])
def test_what_it_cannot_do(quote, note, rewrite):
    """The day one of these is noticed, the README has to stop saying otherwise."""
    says(quote)
    assert diff(extract(note), extract(rewrite)).errors == []


def test_smaller_statements():
    from core.readability import syllables
    from core.slips import KIND_NAMES
    notes = [extract(path.read_text(encoding="utf-8")) for path in (ROOT / "data" / "notes").glob("*.txt")]
    without_a_family = sum(len(facts.unread()) for facts in notes) / sum(len(facts) for facts in notes)
    assert 0.18 < without_a_family < 0.22
    says("One instruction in five fits none of the four kinds")
    assert len(KIND_NAMES) == 11
    says("eleven kinds")
    assert syllables("anticoagulant") < syllables("responsibility")
    names = (ROOT / "data" / "drug_names.txt").read_text(encoding="utf-8").splitlines()
    says(f"{sum(not line.startswith('#') for line in names)} names from the FDA")


def test_what_is_left_without_the_names_i_added(measured, tmp_path):
    out = tmp_path / "results.json"
    subprocess.run([sys.executable, ROOT / "eval.py", "--study", "slips", "--only-fda-names", "--json", out],
                   check=True, capture_output=True)
    fewer, all_names = json.loads(out.read_text())["slips"]["notes"], measured["slips"]["notes"]
    assert fewer["complaints_without_a_slip"] == 0
    assert fewer["noticed"] == all_names["noticed"]
    says(f"the same {of(fewer).replace(' of ', ' of the ')} slips, and still no false alarm",
         f"{len(FDA_DRUGS)} from the FDA, {len(DRUGS - FDA_DRUGS)} more on lists made by hand, and {len(BRAND_TO_GENERIC)} brands")
    read = {med.name for path in (ROOT / "data" / "notes").glob("*.txt")
            for med in extract(path.read_text(encoding="utf-8")).medications}
    says(f"Of the {len(read)} medicines it reads in these notes, {len(read - FDA_DRUGS)} are only on the lists made by hand")
    says('If a note says Rapaflo and the plain version "silodosin (Rapaflo)", it complains', '"stop silodosin 2 days before surgery" alone')
    assert complaints("Rapaflo 8 mg daily.", "Take 8 mg of silodosin (Rapaflo) once a day.") != []
    assert complaints("Stop silodosin 2 days before surgery.", "Stop taking bicalutamide 2 days before surgery.") == []
    says('"lisinopril 10 daily"')
    assert complaints("Lisinopril 10 daily.", "Take 10 mg of lisinopril once a day.") == []
    assert complaints("Lisinopril 10 daily.", "Take 20 mg of lisinopril once a day.") != []
