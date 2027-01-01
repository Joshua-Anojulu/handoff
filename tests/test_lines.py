"""The second reading: what must survive a rewording, and what may change."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.diff import diff
from core.extract import extract
from core.lines import words_in

ROOT = Path(__file__).resolve().parent.parent


def complaints(original: str, rewrite: str) -> list[str]:
    return [item.message() for item in diff(extract(original), extract(rewrite)).errors]


# --- nothing to complain about ---------------------------------------------

@pytest.mark.parametrize("original,rewrite", [
    ("- Ambulate several times daily.", "- Walk around several times a day."),
    ("- Elevate the extremity when seated.", "- Raise your leg when you sit."),
    ("- Keep the dressing dry for 72 hours, then remove it.",
     "- Keep the bandage dry for 3 days. Then take it off."),
    ("- Restrict fluid intake to 1.5 litres daily.",
     "- Drink no more than 1.5 liters of fluid a day."),
    ("- Do not peel off the strips.", "- Do not pull the strips off."),
    ("- Apply ice for 20 minutes every 2 hours while awake.",
     "- Put ice on it for 20 minutes every 2 hours while you are awake."),
    ("- Do not soak the wound for 2 weeks.", "- Do not soak your cut for 14 days."),
    ("- Return to work when you have been afebrile for 48 hours.",
     "- You can go back to work once you have had no fever for 48 hours."),
    ("- Do not miss a dose.", "- Take every dose."),
])
def test_other_words_for_the_same_thing_are_fine(original, rewrite):
    assert complaints(original, rewrite) == []


@pytest.mark.parametrize("one,other", [line.split(" = ") for line in """
remain upright = sit up or stand
stay upright = sit up or stand
upright = sit up or stand
low residue diet = low fiber diet
low-residue diet = low-fiber diet
oxygen continuously = oxygen all the time
continuous oxygen = oxygen all the time
oxygen around the clock = oxygen all the time
crutches at all times = crutches all the time
your pulse = your heart rate
neutropenic = white blood cells are low
neutropenia = low white blood cells
throw out the rest = discard the rest
throw away the rest = discard the rest
avoid face and axillae = avoid face and armpits
the left axilla = the left armpit
to catch up = to compensate
clean with normal saline = cleanse with salt water
rinse with saline = rinse with salt water
BRAT diet = bland food
bland diet = bland food
for insomnia = for trouble sleeping
if you cannot sleep = if you have trouble sleeping
if you can't sleep = if you have trouble sleeping
TED hose = compression stockings
tight stockings = support stockings
walk as tolerated = walk as you feel able
rotate sites = use a different spot each time
rotate injection sites = use a different spot each time
rotate the site = use a different spot each time
anaphylaxis = a severe allergic reaction
fever or rigors = fever or shaking chills
leave it open to air = leave it uncovered
before you use the bathroom = before you go to the bathroom
it will drop off = it will come off
advance diet as tolerated = go back to your usual food step by step as your stomach allows
advance your diet as tolerated = go back to your usual food step by step as your stomach allows
refrigerate it = keep it in the fridge
recheck it = test it again
insert nothing = push nothing in
""".strip().splitlines()])
def test_what_other_people_say_for_it(one, other):
    assert words_in(one) == words_in(other)


def test_an_explanation_may_come_and_go():
    note = "- Do not smoke near the oxygen."
    explained = note + " This is a fire hazard."
    assert complaints(explained, note) == complaints(note, explained) == []


def test_at_most_can_be_said_in_many_ways():
    ways = ("Do not exceed 6 tablets in 24 hours.", "Not more than 6 tablets in 24 hours.",
            "Limit to 6 tablets per day.", "Do not take more than 6 tablets a day.",
            "Maximum 6 tablets in one day.")
    for one in ways:
        for other in ways:
            assert complaints(f"- Oxycodone 5 mg PO q6h PRN. {one}",
                              f"- Oxycodone 5 mg PO q6h PRN. {other}") == [], (one, other)


# --- what fits none of the four families -----------------------------------

def test_a_dropped_line_that_is_no_medicine_visit_warning_or_ban():
    """This was the largest hole: a rewrite could lose every such line and
    still score 1.000."""
    kept = "- Take furosemide 40 mg PO QD.\n"
    dropped = "- Weigh yourself each morning and record the value.\n"
    result = diff(extract(kept + dropped), extract(kept))
    assert [item.kind for item in result.errors] == ["omission"]
    assert "Weigh yourself" in result.errors[0].message()
    assert result.fidelity == 0.5


@pytest.mark.parametrize("dropped", ["Restrict sodium intake to under 2 grams daily.",
                                     "Restrict fluid intake to 1.5 litres daily."])
def test_one_limit_does_not_stand_in_for_the_one_next_to_it(dropped):
    note = "Restrict sodium intake to under 2 grams daily. Restrict fluid intake to 1.5 litres daily."
    assert complaints(note, note.replace(dropped, "").strip()) == [
        f'The rewrite has nothing like "{dropped}"']


def test_a_heading_or_a_warning_sign_does_not_stand_in_for_a_dropped_line():
    """"Test your urine for ketones" can go missing while a heading about blood
    sugar and the warning sign "ketones" both stay."""
    note = ("CHECKING YOUR BLOOD SUGAR\n- Check your blood sugar every 4 hours.\n"
            "- If your blood sugar is over 250 mg/dL, test your urine for ketones.\n\n"
            "Call the clinic if you have:\n- Ketones in your urine\n")
    shorter = note.replace("- If your blood sugar is over 250 mg/dL, test your urine for ketones.\n", "")
    assert complaints(note, shorter) == [
        'The rewrite has nothing like "If your blood sugar is over 250 mg/dL, test your urine for ketones."']


def test_an_invented_line():
    assert complaints("- Take furosemide 40 mg PO QD.",
                      "- Take furosemide 40 mg PO QD.\n- Drink cranberry juice every morning."
                      ) == ['The rewrite adds "Drink cranberry juice every morning."']


@pytest.mark.parametrize("original,slip,said", [
    ("- Restrict sodium intake to under 2 grams daily.", ("2 grams", "4 grams"),
     '"under 2 grams" became "under 4 grams"'),
    ("- Restrict sodium intake to under 2 grams daily.", ("under", "over"),
     '"under 2 grams" became "over 2 grams"'),
    ("- Restrict sodium intake to under 2 grams daily.", ("daily", "weekly"),
     '"daily" became "weekly"'),
    ("- Bleeding that will not stop after 10 minutes. Call 911 for bleeding.",
     ("10 minutes", "10 hours"), '"after 10 minutes" became "after 10 hours"'),
    ("- Oxycodone 5 mg PO q6h PRN. Do not exceed 6 tablets in 24 hours.",
     ("24 hours", "24 days"), '"24 days"'),
    ("- Return to the ED immediately for chest pain.", ("immediately", "next week"),
     '"next week" is new'),
])
def test_a_number_a_unit_or_a_direction_that_changed(original, slip, said):
    found = complaints(original, original.replace(*slip))
    assert found and said in found[0], found


def test_a_dose_in_milliequivalents_is_a_dose():
    """Potassium is dosed in mEq. The unit was in no table, so the dose of the
    one medicine here that can stop a heart was never compared."""
    note = "- Potassium chloride 20 mEq PO QD for 7 days."
    assert complaints(note, note.replace("20", "40")) == [
        "The dose for potassium chloride changed from 20 to 40."]


def test_every_name_in_a_list_counts():
    """The first reading files all three under painkillers to avoid."""
    note = "- Do not take aspirin, ibuprofen, or naproxen."
    assert "aspirin" in complaints(note, note.replace("aspirin, ", ""))[0]


def test_calling_the_wrong_place():
    note = "Call the surgical office right away for fever over 101 F."
    assert "surgeon" in complaints(note, note.replace("surgical", "dental"))[0]


@pytest.mark.parametrize("original,rewrite", [
    ("- Do not peel off the strips.", "- Peel off the strips."),
    ("- Do not apply powder to the incision.", "- Put powder on your cut."),
    ("- Do not drive for 5 days, and not at all while taking oxycodone.",
     "- Drive for 5 days. Do not drive at all while you take oxycodone."),
    ("- Do not miss a dose. If you miss one, take it when you remember.",
     "- Miss a dose. If you do miss one, take it when you remember."),
    ("- Return to work when you have been afebrile for 48 hours.",
     "- You can go back to work once you have had fever for 48 hours."),
])
def test_a_lost_not(original, rewrite):
    assert any('"not"' in message for message in complaints(original, rewrite))


def test_a_lost_not_that_only_the_rewrite_leads_to():
    """Seen from the note, another sentence about a dose of warfarin looks
    closer than the one that lost its "not"."""
    note, rewrite = ((ROOT / "data" / folder / "afib-warfarin.txt").read_text(encoding="utf-8")
                     for folder in ("notes", "rewrites"))
    assert complaints(note, rewrite) == []
    assert complaints(note, rewrite.replace("Do not take two doses", "Take two doses")) == [
        'The "not" is gone from "Do not double a dose to compensate."']


@pytest.mark.parametrize("was,now", [("Do not skip your", "Skip your"), ("you are not eating", "you are eating")])
def test_a_lost_not_next_to_another_one(was, now):
    """"Do not skip your insulin, even if you are not eating" has two, and each of them counts."""
    note, rewrite = ((ROOT / "data" / folder / "dka.txt").read_text(encoding="utf-8") for folder in ("notes", "rewrites"))
    line = "Do not skip your long-acting insulin, even if you are not eating."
    assert complaints(note, rewrite) == [] and line in rewrite
    assert complaints(note, rewrite.replace(line, line.replace(was, now)))


def test_a_dropped_line_does_not_make_the_not_next_to_it_new():
    note = "- Do not miss a dose. If you miss one, take it as soon as you remember."
    assert complaints(note, "- Do not miss a dose.") == [
        'The rewrite has nothing like "If you miss one, take it as soon as you remember."']


def test_a_double_no_is_not_a_lost_not():
    assert complaints("- Do not skip your insulin glargine 18 units QHS.",
                      "- Do not skip your insulin glargine 18 units at bedtime.") == []


def test_the_second_reading_rescues_words_the_tables_do_not_know():
    """"Pain or swelling in one calf" is calf pain, in no table. The first
    reading calls it dropped, the second finds the line."""
    result = diff(extract("Call the office for:\n- Unilateral calf pain or edema"),
                  extract("Call the office if you have:\n- Swelling, or any pain, in one calf"))
    assert result.errors == []
    assert any(item.field == "wording" for item in result.softenings)


def test_the_labels_have_no_text_and_are_still_comparable():
    from core.schema import FactSet, Medication
    one, other = (FactSet(medications=[Medication("aspirin", dose)]) for dose in (81, 325))
    assert [item.field for item in diff(one, other).errors] == ["dose"]
