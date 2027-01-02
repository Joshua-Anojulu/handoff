"""Medicines that no list has. They are read like the ones on the lists, as soon as one of them has a dose."""
from __future__ import annotations

from pathlib import Path

import pytest

from core.diff import diff
from core.extract import extract
from core.names import read_alike, unlisted
from core.vocab import BRAND_TO_GENERIC, DRUGS

ORDER = "- {} 0.4 mg PO QHS."


def complaints(original: str, rewrite: str) -> list[str]:
    return [item.message() for item in diff(extract(original), extract(rewrite)).errors]


def names(text: str) -> set[str]:
    return set(unlisted(text))


def test_these_are_on_no_list():
    known = {part for name in (*DRUGS, *BRAND_TO_GENERIC, *BRAND_TO_GENERIC.values()) for part in name.split()}
    assert not known & {"silodosin", "bicalutamide", "flutamide", "cyproheptadine", "orphenadrine", "rapaflo", "acenocoumarol",
                        "lacosamide", "zonisamide", "aclidinium", "semglee", "icodec", "efsitora"}


@pytest.mark.parametrize("line", [
    "{}: take 0.4 mg by mouth at bedtime.", "Take 0.4 mg of {} by mouth at bedtime.",
    "{} (for your prostate): take 0.4 mg by mouth at bedtime.", "Take one tablet of {} by mouth at bedtime.",
    "Take {} 0.4 mg by mouth at bedtime.", "Start {} 0.4 mg PO QHS.", "Resume {} 0.4 mg PO QHS.",
    "Your new medicine: {} 0.4 mg PO QHS.", "At bedtime, {} 0.4 mg PO.", "NEW: {} 0.4 mg PO QHS.",
    "{} (Rapaflo) 0.4 mg PO QHS.", "{}, 0.4 mg PO QHS.", "{} 2 tablets PO QHS.", "{} one tablet PO QHS.",
    "{} tabs 0.4 mg PO QHS.", "{} 5% cream BID.", "{} extended-release 25 mg PO daily.", "{} citrate 10 mEq PO BID.",
    "{} inhaler 2 puffs daily.", "{} 18 micrograms inhaled daily.", "{} 25 to 50 mg PO q6h PRN itching.",
    "{} 25-50 mg PO q6h.", "Warfarin 5 mg PO QHS and {} 0.4 mg PO QHS.", "Do not take {}.",
    "Do not take iron, {}, or antacids within 2 hours of a dose.", "Avoid {}.", "Stop taking {}.",
    "{} XL 10 mg PO daily.", "{} SC 2.5 mg daily.", "{} PO 10 mg daily.", "{} by mouth, 10 mg once a day.", "Take 10 mg {} PO daily.",
    "{} 50,000 units PO weekly.", "{} 2 mg/mL 5 mL PO daily.", "{} 2 teaspoons PO q4h PRN cough.",
    "Take 2 teaspoons of {} by mouth every 4 hours.", "{} 1 patch weekly.", "Put on 1 {} patch every week.",
    "Take one {} capsule by mouth at bedtime.", "{} acid 500 mg PO TID.", "{} 0.1% cream to the rash BID.",
    "Take your allergy medicine ({}) 10 mg by mouth once a day.", "Take 10 mg of your water pill ({}) by mouth once a day.",
])
def test_one_for_another(line):
    """This went through without a word, because neither name meant anything."""
    line = "- " + line
    assert complaints(line.format("silodosin"), line.format("silodosin")) == []
    swapped = " ".join(complaints(line.format("silodosin"), line.format("bicalutamide"))).lower()
    assert "silodosin" in swapped and "bicalutamide" in swapped


@pytest.mark.parametrize("slip,remark", [
    ("Take cyproheptadine 25 mg by mouth every 6 hours for itching.", 'changed from "every 6 hours as needed"'),
    ("Take cyproheptadine 50 mg by mouth every 6 hours if you need it for itching.", "changed from 25 to 50"),
    ("Take cyproheptadine 25 mg by mouth every 8 hours if you need it for itching.", '"every 8 hours as needed"'),
    ("Put cyproheptadine 25 mg on your skin every 6 hours if you need it for itching.", "changed from oral to topical"),
    ("Take 25 mg by mouth every 6 hours if you need it for itching.", "Cyproheptadine is missing"),
])
def test_everything_about_it_is_compared(slip, remark):
    original = "- Cyproheptadine 25 mg PO q6h PRN itching."
    assert complaints(original, "- Take cyproheptadine 25 mg by mouth every 6 hours if you need it for itching.") == []
    assert any(remark in found for found in complaints(original, "- " + slip)), complaints(original, "- " + slip)


def test_from_then_on_it_is_known_in_the_whole_text():
    note = "- Silodosin 0.4 mg PO QHS.\n- Stop {} 2 days before surgery.\n- Do not drive while taking {}."
    same = note.format("silodosin", "silodosin")
    assert complaints(same, same) == []
    assert complaints(same, note.format("bicalutamide", "silodosin"))
    assert complaints(same, note.format("silodosin", "bicalutamide"))
    # Without a dose, and without a ban, nothing says that it is a medicine.
    alone = "- Stop {} 2 days before surgery."
    assert complaints(alone.format("silodosin"), alone.format("bicalutamide")) == []


def test_two_that_trade_places():
    """Both names are still somewhere in the text."""
    found = complaints("- Silodosin 0.4 mg PO QHS.\n- Bicalutamide 5 mg PO daily.",
                       "- Bicalutamide 0.4 mg by mouth at bedtime.\n- Silodosin 5 mg by mouth once a day.")
    assert any("dose for silodosin" in remark for remark in found)
    assert any("dose for bicalutamide" in remark for remark in found)


def test_the_word_behind_insulin_says_which():
    assert complaints("- Insulin icodec 70 units weekly.", "- Insulin efsitora 70 units weekly.")


@pytest.mark.parametrize("one,other", [
    ("Calcium citrate 950 mg", "Potassium citrate 950 mg"), ("Sodium bicarbonate 650 mg", "Potassium bicarbonate 650 mg"),
    ("Vitamin B12 1000 mcg", "Vitamin D3 1000 mcg"), ("Morphine sulfate 15 mg", "Morphine tartrate 15 mg"),
])
def test_half_a_name_can_make_the_difference(one, other):
    assert complaints(f"- {one} PO daily.", f"- Take {one} by mouth once a day.") == []
    assert complaints(f"- {one} PO daily.", f"- Take {other} by mouth once a day.")


@pytest.mark.parametrize("original,rewrite", [
    # the same medicine with less around it
    ("Silodosin capsule 0.4 mg PO QHS.", "Silodosin: take 0.4 mg by mouth at bedtime."),
    ("Mirabegron extended-release 25 mg PO daily.", "Mirabegron: take 25 mg by mouth once a day."),
    ("Amlodipine besylate 5 mg PO daily.", "Take amlodipine 5 mg by mouth once a day."),
    ("Doxycycline hyclate 100 mg PO BID for 7 days.", "Take doxycycline 100 mg by mouth twice a day for 7 days."),
    ("Insulin lispro KwikPen 6 units subcutaneous with meals.", "Insulin lispro: inject 6 units under the skin with meals."),
    ("Tiotropium Respimat 2 puffs daily.", "Tiotropium: breathe in 2 puffs once a day."),
    ("Warfarin dose 5 mg PO daily.", "Take warfarin 5 mg by mouth once a day."),
    ("Lisinopril tabs 10 mg PO daily.", "Take lisinopril 10 mg by mouth once a day."),
    # an everyday word in front of an amount
    ("Take 0.4 mg PO QHS.", "Take 0.4 mg by mouth at bedtime."),
    ("Carbohydrates 45 g at each meal.", "Eat 45 g of carbs at each meal."),
    ("Protein 60 g daily.", "Eat 60 g of meat, fish or beans a day."),
    ("Sodium 2 g daily.", "Keep salt under 2 g a day."),
    ("Oral fluids 2000 mL per day.", "Drink 2000 mL a day."),
    ("Do not exceed 6 tablets in 24 hours.", "Never take more than 6 tablets in 24 hours."),
    ("Call for blood glucose above 300 mg/dL.", "Call if your blood sugar is above 300 mg/dL."),
    ("Polyethylene glycol: dissolve 17 g in a cup of water daily.", "Polyethylene glycol: mix 17 g into a cup of water once a day."),
    ("Furosemide: take an extra 40 mg if you gain 3 pounds in a day.", "Furosemide: take another 40 mg if you gain 3 pounds in a day."),
    ("Empty the drain when it reaches 30 mL.", "Empty the drain when it has 30 mL in it."),
    ("Flush the line with normal saline 10 mL daily.", "Flush the line with 10 mL of salt water once a day."),
    ("Analgesic 2 tablets PO q6h PRN.", "Take 2 tablets of your painkiller by mouth every 6 hours if you need it."),
    # in a ban
    ("Do not take ibuprofen, naproxen, or any other NSAIDs.", "Do not take ibuprofen, naproxen or any other NSAID."),
    ("Do not take baths.", "Do not take a bath."),
    ("Warfarin dose 5 mg PO daily.\n- Take the missed dose as soon as you remember.",
     "Warfarin dose 5 mg by mouth once a day.\n- If you miss a pill, take it as soon as you remember."),
])
def test_what_is_no_name_gives_no_complaint(original, rewrite):
    assert complaints("- " + original, "- " + rewrite) == []


@pytest.mark.parametrize("original,rewrite", [
    # A plain text says what a medicine is for and what kind it is, often where the name stands in the note.
    ("Bicalutamide 5 mg PO daily.", "Take your prostate pill (bicalutamide) 5 mg by mouth once a day."),
    ("Orphenadrine 750 mg PO TID.", "Take your muscle relaxer, orphenadrine, 750 mg by mouth 3 times a day."),
    ("Orphenadrine 750 mg PO TID.", "Take your muscle relaxant (orphenadrine) 750 mg by mouth 3 times a day."),
    ("Acenocoumarol 150 mg PO BID.", "Your blood thinner: acenocoumarol 150 mg by mouth twice a day."),
    ("Bicalutamide 5 mg PO daily.", "Bicalutamide for your prostate: 5 mg by mouth once a day."),
    ("Cyproheptadine 25 mg PO QHS.", "Cyproheptadine for itching: 25 mg by mouth at bedtime."),
    ("Lacosamide 50 mg PO BID.", "Take 50 mg of your seizure medicine (lacosamide) by mouth twice a day."),
    ("Lacosamide 50 mg PO BID.", "Lacosamide is your seizure medicine. Take 50 mg by mouth twice a day."),
    ("Warfarin 5 mg PO daily.", "Warfarin is your blood thinner. Take 5 mg by mouth once a day."),
    ("Lacosamide 50 mg PO BID.", "Take 1 tablet (50 mg) of lacosamide by mouth twice a day."),
    ("Warfarin 5 mg PO daily.", "Take one tablet (5 mg) of warfarin by mouth once a day."),
    ("Warfarin 1 tablet PO daily.", "Take 1 warfarin tablet by mouth once a day."),
    ("Silodosin 1 capsule PO QHS.", "Take one silodosin capsule by mouth at bedtime."),
    ("Do not take decongestants.", "Do not take cold pills."),
    ("Partial weight bearing 25% on the right leg.", "Put only a quarter (25%) of your weight on your right leg."),
    ("Heparin 5,000 units subcutaneous BID.", "Inject heparin 5000 units under the skin twice a day."),
    ("Timolol 0.5% 1 drop in each eye BID.", "Put 1 drop of timolol 0.5% in each eye twice a day."),
    ("Ciprofloxacin 4 drops AD BID.", "Put 4 drops of ciprofloxacin in your right ear twice a day."),
    ("Ciprofloxacin 1 drop OS QID.", "Put 1 drop of ciprofloxacin in your left eye 4 times a day."),
    ("Warfarin 5 mg PO daily. Drink 2000 mL of water daily.", "Take warfarin 5 mg by mouth once a day. Drink 2000 mL of water a day."),
])
def test_a_medicine_may_be_described(original, rewrite):
    assert complaints("- " + original, "- " + rewrite) == []


@pytest.mark.parametrize("original,rewrite,remark", [
    ("Ciprofloxacin 4 drops in the left ear BID.", "Put 4 drops of ciprofloxacin in your left eye twice a day.", "from otic to ophthalmic"),
    ("Ciprofloxacin 4 drops AU BID.", "Put 4 drops of ciprofloxacin in both eyes twice a day.", "from otic to ophthalmic"),
    ("Warfarin 5 mg PO daily.", "Put warfarin 5 mg in your right ear once a day.", "from oral to otic"),
    ("Ciprofloxacin 1 drop OS QID.", "Put 1 drop of ciprofloxacin in your left ear 4 times a day.", "from ophthalmic to otic"),
    ("Silodosin 1 capsule PO QHS.", "Take 1 capsule by mouth at bedtime.", "Silodosin is missing"),
    ("Lacosamide 50 mg PO BID.", "Take 1 tablet (100 mg) of lacosamide by mouth twice a day.", "from 50 to 100"),
    ("Lacosamide 50 mg PO BID.", "Take 2 tablets (50 mg) of lacosamide by mouth twice a day.", "from 50 to 2"),
    ("Lacosamide 50 mg PO BID.", "Lacosamide is your seizure medicine. Take 500 mg by mouth twice a day.", "from 50 to 500"),
    ("Warfarin 1 tablet PO daily.", "Take 2 warfarin tablets by mouth once a day.", "from 1 to 2"),
    ("Heparin 5,000 units subcutaneous BID.", "Inject heparin 50,000 units under the skin twice a day.", "from 5000 to 50000"),
    ("Timolol 0.5% 1 drop in each eye BID.", "Put 1 drop of timolol 0.25% in each eye twice a day.", "0.25%"),
    ("Bicalutamide 5 mg PO daily.", "Take your prostate pill (flutamide) 5 mg by mouth once a day.", "Flutamide is not in the original"),
    ("Lacosamide 50 mg PO BID.", "Take 50 mg of your seizure medicine (zonisamide) by mouth twice a day.", "Zonisamide is not in the original"),
    ("Tiotropium Respimat 2 puffs daily.", "Aclidinium: breathe in 2 puffs once a day.", "Aclidinium is not in the original"),
    ("Avoid grapefruit.", "Avoid milk.", 'nothing like "Avoid grapefruit."'),
])
def test_and_still_has_to_be_the_same(original, rewrite, remark):
    found = complaints("- " + original, "- " + rewrite)
    assert any(remark in one for one in found), found


def test_a_word_that_we_may_not_know_needs_more_than_a_dose():
    """It counts if it is in both texts, if another one has its dose, or if the sentence can only be about a medicine."""
    def also(original, rewrite):
        return read_alike(extract(original), extract(rewrite))[0].also
    assert names("- Psyllium 1 tablet.") == {"psyllium"}
    assert also("- Psyllium 1 tablet.", "- Take 1 tablet.") == ()
    assert also("- Psyllium 1 tablet.", "- Take your psyllium.") == ("psyllium",)
    assert also("- Psyllium 1 tablet.", "- Wheatgrass 1 tablet.") == ("psyllium", "wheatgrass")
    assert also("- Psyllium 1 tablet.", "- Wheatgrass 2 tablets.") == ()
    assert also("- Psyllium 5 mg PO daily.", "- Take 5 mg by mouth once a day.") == ("psyllium",)


def test_brands():
    for brand, generic in BRAND_TO_GENERIC.items():
        for one, other in ((brand, generic), (generic, brand)):
            found = complaints(f"- {one.capitalize()} 10 mg PO daily.", f"- Take {other} 10 mg by mouth once a day.")
            assert found == [], f"{one} -> {other}"
    # That Rapaflo is silodosin is on no list, so the new name is worth a look. The dose is still there.
    assert complaints("- Rapaflo 0.4 mg PO QHS.", "- Take silodosin (Rapaflo) 0.4 mg by mouth at bedtime.") == [
        "Silodosin is not in the original."]
    assert complaints("- Semglee 18 units subcutaneous QHS.",
                      "- Semglee (insulin glargine): inject 18 units under the skin at bedtime.") == [
        "Insulin glargine is not in the original."]


def test_the_notes_have_a_list_for_every_medicine():
    """So what the README's tables owe to this rule is next to nothing, and only `--only-fda-names` shows what it is worth."""
    root = Path(__file__).resolve().parent.parent / "data"
    for path in (*root.glob("notes/*.txt"), *root.glob("rewrites/*.txt")):
        sure = {name for name, (certain, _) in unlisted(path.read_text(encoding="utf-8")).items() if certain}
        assert sure == set(), path.name


@pytest.mark.parametrize("name", ["iron", "antacids", "silodosin"])
def test_a_medicine_that_is_forbidden_on_one_side_and_taken_on_the_other(name):
    """The name is in both texts, so nobody may say that it isn't."""
    never, take = f"- Do not take {name}.", f"- Take {name} 5 mg by mouth once a day."
    assert f"Taking {name} is not in the original." in complaints(never, take)
    assert f"Taking {name} is missing from the rewrite." in complaints(take, never)


def test_only_a_schedule_leaves_no_doubt():
    """"Psyllium 5 mg." may be a medicine. "Psyllium 5 mg PO daily." can't be anything else."""
    assert unlisted("- Psyllium 5 mg.")["psyllium"][0] is False
    assert unlisted("- Psyllium 5 mg PO daily.")["psyllium"][0] is True
    assert unlisted("- Take 5 mg psyllium daily.")["psyllium"][0] is False, "the word behind a dose may be anything"


def test_a_forbidden_dose_is_no_order():
    for line in ("Do not take silodosin 0.4 mg with grapefruit.", "Above 0.4 mg, do not take silodosin."):
        found = extract("- " + line, ("silodosin",))
        assert found.medications == [] and [r.activity for r in found.restrictions] == ["taking silodosin"]


def test_a_dose_in_the_next_sentence_belongs_to_the_medicine_before_it():
    def doses(text):
        return {m.name: m.dose for m in extract("- " + text).medications}
    assert doses("Warfarin is your blood thinner. Take 5 mg once a day.") == {"warfarin": 5.0}
    assert doses("Warfarin 5 mg once a day. Take 2 tablets of acetaminophen if it hurts.") == {"warfarin": 5.0, "acetaminophen": 2.0}
    both = "Warfarin 5 mg once a day. Take 10 mg on Sundays for 3 weeks."
    assert doses(both) == {"warfarin": 5.0} and extract("- " + both).medications[0].duration_days is None, "the first order stays"
    assert doses("Warfarin is your blood thinner. Drink 500 mL of water.") == {}
    assert doses("Warfarin is your blood thinner.\n- Take 5 mg once a day.") == {}, "another line is another matter"


def test_a_percentage_is_a_medicine_only_on_the_skin_or_in_an_eye():
    assert names("- Ciclopirox 1% shampoo twice weekly.") == {"ciclopirox"}
    assert names("- Brimonidine 0.2% 1 drop in each eye BID.") == {"brimonidine"}
    assert names("- Ejection fraction 35%. Humidity 50% in the bedroom.") == set()
