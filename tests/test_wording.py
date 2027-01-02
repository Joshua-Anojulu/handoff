"""Everyday wordings of one order. Each row has the note, a plain version that is faithful, and the same plain version
with one thing wrong. The first may bring no complaint and the second has to bring one."""
from __future__ import annotations

import time
from pathlib import Path

import pytest

from core.diff import diff
from core.extract import extract
from core.lines import words_in

ROOT = Path(__file__).resolve().parent.parent

ROWS = {
    # one medicine, several sentences
    "the dose comes later": (
        "Warfarin 5 mg PO QD.",
        "Warfarin is your blood thinner. Take 5 mg by mouth once a day.",
        "Warfarin is your blood thinner. Take 7.5 mg by mouth once a day."),
    "the name comes last": (
        "Metformin 500 mg PO BID with meals.",
        "Take 500 mg by mouth twice a day with your meals. This medicine is metformin.",
        "Take 500 mg by mouth twice a day before your meals. This medicine is metformin."),
    "how often comes last": (
        "Ondansetron 4 mg PO q8h PRN nausea.",
        "If you feel sick to your stomach, take 4 mg of ondansetron by mouth. You can do this every 8 hours.",
        "If you feel sick to your stomach, take 4 mg of ondansetron by mouth. You can do this every 4 hours."),
    "each shot": (
        "Enoxaparin 40 mg subcutaneously daily.",
        "Inject enoxaparin under your skin once a day. Each shot is 40 mg.",
        "Inject enoxaparin under your skin once a day. Each shot is 80 mg."),
    "the next step without a then": (
        "Prednisone 40 mg PO QD for 5 days, then 20 mg PO QD for 5 days.",
        "Take 40 mg of prednisone by mouth once a day for 5 days. For the next five days, take 20 mg once a day.",
        "Take 40 mg of prednisone by mouth once a day for 5 days. For the next five days, take 30 mg once a day."),
    "three steps in one sentence": (
        "Prednisone 40 mg for 3 days, then 20 mg for 3 days, then 10 mg for 3 days.",
        "Prednisone: take 40 mg for 3 days, then 20 mg for 3 days. After that, take 10 mg for 3 days.",
        "Prednisone: take 40 mg for 3 days, then 20 mg for 3 days. After that, take 5 mg for 3 days."),
    "three steps without a then": (
        "Nicotine patch 21 mg daily for 6 weeks, then 14 mg daily for 2 weeks, then 7 mg daily for 2 weeks.",
        "Wear a 21 mg nicotine patch every day for 6 weeks, a 14 mg patch for the next 2 weeks and a 7 mg patch for the last 2 weeks.",
        "Wear a 21 mg nicotine patch every day for 6 weeks, a 14 mg patch for the next 2 weeks and a 9 mg patch for the last 2 weeks."),
    "two names, one medicine": (
        "Acetaminophen 650 mg PO q6h PRN pain.",
        "Acetaminophen (Tylenol): take 650 mg by mouth every 6 hours as needed for pain.",
        "Acetaminophen (Tylenol): take 650 mg by mouth every 6 hours for pain."),
    "when you need it": (
        "Albuterol 2 puffs q4h PRN wheezing.",
        "Albuterol: breathe in 2 puffs every 4 hours when you need it for wheezing.",
        "Albuterol: breathe in 2 puffs every 4 hours for wheezing."),

    "only when you need it": (
        "Ondansetron 4 mg PO q8h PRN.",
        "Take 4 mg of ondansetron by mouth every 8 hours. Take it only when you need it.",
        "Take 4 mg of ondansetron by mouth every 8 hours. Take all of it."),

    "when it is the symptom that says so": (
        "Albuterol 2 puffs q6h PRN.",
        "When you wheeze, breathe in 2 puffs of albuterol. You can do it every 6 hours.",
        "Breathe in 2 puffs of albuterol every 6 hours."),
    "a reason with a not in it": (
        "Trazodone 50 mg PO QHS PRN insomnia.",
        "If you cannot sleep, take 50 mg of trazodone by mouth at bedtime.",
        "If you cannot sleep, do not take 50 mg of trazodone by mouth at bedtime."),
    "a dose in front of a not": (
        "Methotrexate 15 mg PO weekly, never daily. Folic acid 1 mg PO QD.",
        "Methotrexate is for once a week. Take 15 mg, and never take it daily. Take 1 mg of folic acid once a day.",
        "Methotrexate is for once a week. Take 25 mg, and never take it daily. Take 1 mg of folic acid once a day."),

    # one amount, said in another way
    "tablets and their strength": (
        "Torsemide 20 mg tablets, 2 tablets PO QD.",
        "Take two torsemide tablets by mouth once a day. Each one has 20 mg.",
        "Take three torsemide tablets by mouth once a day. Each one has 20 mg."),
    "one tablet and its strength": (
        "Amoxicillin 500 mg PO TID.",
        "Take one amoxicillin capsule (500 mg) by mouth three times a day.",
        "Take two amoxicillin capsules (500 mg) by mouth three times a day."),
    "one tablet without a strength": (
        "Senna 1 tablet PO at bedtime.",
        "Take one senna tablet by mouth before you go to bed.",
        "Take senna by mouth before you go to bed."),
    "grams and milligrams": (
        "Ceftriaxone 1 g IV daily.",
        "You will get 1,000 mg of ceftriaxone into a vein once a day.",
        "You will get 100 mg of ceftriaxone into a vein once a day."),
    "micrograms and milligrams": (
        "Levothyroxine 0.1 mg PO QD.",
        "Take 100 mcg of levothyroxine by mouth once a day.",
        "Take 100 mg of levothyroxine by mouth once a day."),
    "half of a tablet": (
        "Metoprolol 25 mg, take half a tablet PO BID.",
        "Take half of a metoprolol 25 mg tablet by mouth twice a day.",
        "Take a metoprolol 25 mg tablet by mouth twice a day."),
    "a number right in front of the name": (
        "Aspirin 1 tablet PO QD.",
        "Take one aspirin by mouth once a day.",
        "Take two aspirin by mouth once a day."),
    "a range of tablets": (
        "Oxycodone 5 mg tablets, 1 to 2 tablets PO q6h PRN pain.",
        "Take 1 or 2 short-acting oxycodone tablets (5 mg each) by mouth every 6 hours as needed for pain.",
        "Take 1 or 2 short-acting oxycodone tablets (10 mg each) by mouth every 6 hours as needed for pain."),
    "a number without a unit": (
        "Call if the baby has fewer than 6 wet diapers a day.",
        "Call us if your baby wets less than 6 diapers in a day.",
        "Call us if your baby wets less than 4 diapers in a day."),
    "a limit said with a not": (
        "Limit potassium to 2 g per day.",
        "Eat no more than 2 grams of potassium a day.",
        "Eat no less than 2 grams of potassium a day."),
    "spoons": (
        "Guaifenesin 10 mL PO q4h PRN cough.",
        "Take 2 teaspoons of guaifenesin by mouth every 4 hours as needed for your cough.",
        "Take 2 tablespoons of guaifenesin by mouth every 4 hours as needed for your cough."),
    "the old dose is over": (
        "Lisinopril increased from 10 mg to 20 mg PO QD.",
        "Your lisinopril goes up from 10 mg. You now take 20 mg by mouth once a day.",
        "Your lisinopril goes up from 10 mg. You now take 40 mg by mouth once a day."),
    "a fever in two scales": (
        "Call the clinic for fever over 101 F.",
        "Call the clinic if you have a fever over 38.3\u00b0C.",
        "Call the clinic if you have a fever over 39\u00b0C."),
    "a pulse has no unit": (
        "Hold digoxin for a pulse below 55.",
        "Skip your digoxin if your pulse is below 55.",
        "Skip your digoxin if your pulse is below 65."),

    # how often
    "every other day": (
        "Change the dressing every other day.",
        "Put on a new bandage every other day.",
        "Put on a new bandage every other week."),
    "times a week": (
        "Estradiol cream 1 g twice weekly.",
        "Use 1 gram of estradiol cream two times a week.",
        "Use 1 gram of estradiol cream two times a day."),
    "a day of the week": (
        "Alendronate 70 mg PO weekly.",
        "Take 70 mg of alendronate by mouth every Sunday.",
        "Take 70 mg of alendronate by mouth every day."),

    "times daily": (
        "Cephalexin 500 mg PO QID for 7 days.",
        "Take 500 mg of cephalexin by mouth 4 times daily for 7 days.",
        "Take 500 mg of cephalexin by mouth 2 times daily for 7 days."),
    "with each meal": (
        "Sevelamer 800 mg PO TID with meals.",
        "Take 800 mg of sevelamer by mouth with each meal.",
        "Take 800 mg of sevelamer by mouth at bedtime."),
    "once a day, at which time": (
        "Simvastatin 20 mg PO QHS.",
        "Take 20 mg of simvastatin by mouth once a day at bedtime.",
        "Take 20 mg of simvastatin by mouth once a day in the morning."),
    "every 7 days": (
        "Change the dressing every 7 days.",
        "Put on a new bandage once a week.",
        "Put on a new bandage once a day."),
    "morning or night": (
        "Wear the splint every night.",
        "Put your splint on at bedtime.",
        "Put your splint on every morning."),
    "two strengths in one pill": (
        "Percocet 5/325, 1 tablet PO q6h PRN pain.",
        "Percocet 5/325: take one tablet by mouth every 6 hours as needed for pain.",
        "Percocet 10/325: take one tablet by mouth every 6 hours as needed for pain."),
    "on which days": (
        "Your dialysis is on Mondays, Wednesdays and Fridays.",
        "You have dialysis every Monday, Wednesday and Friday.",
        "You have dialysis every Monday, Thursday and Friday."),

    # with what, and where
    "before or after a meal": (
        "Omeprazole 20 mg PO QD 30 minutes before breakfast.",
        "Take 20 mg of omeprazole by mouth once a day, 30 minutes before you eat breakfast.",
        "Take 20 mg of omeprazole by mouth once a day, 30 minutes after you eat breakfast."),
    "which side": (
        "No lifting with the left arm for 4 weeks.",
        "For 4 weeks, do not lift anything with your left arm.",
        "For 4 weeks, do not lift anything with your right arm."),
    "skip it if you are not eating": (
        "Insulin aspart 5 units with meals, hold if not eating.",
        "Inject 5 units of insulin aspart with your meals. If you are not eating, skip that dose.",
        "Inject 5 units of insulin aspart with your meals. If you are not eating, take that dose."),

    # bans, visits and warnings
    "a list after one no": (
        "No driving, swimming, or climbing ladders for 2 weeks.",
        "For 2 weeks, do not drive, do not swim and do not climb ladders.",
        "For 2 weeks, do not drive and do not climb ladders. You can swim."),
    "all except one": (
        "Resume home medications except lisinopril.",
        "Go back to your usual medicines, but do not take lisinopril.",
        "Go back to your usual medicines and lisinopril."),
    "a medicine on hold": (
        "Hold aspirin for 5 days.",
        "Stop taking aspirin for 5 days.",
        "Keep taking aspirin for 5 days."),
    "hold is do not take": (
        "Hold apixaban until 2 days after the procedure.",
        "Do not take apixaban until 2 days after the procedure.",
        "Take apixaban until 2 days after the procedure."),
    "do not stop is go on": (
        "Do not stop taking prednisone suddenly.",
        "Do not suddenly stop taking your prednisone.",
        "Suddenly stop taking your prednisone."),
    "keep taking it": (
        "Do not stop taking prednisone without calling us.",
        "Keep taking your prednisone, and do not stop it without calling us.",
        "Stop taking your prednisone without calling us."),
    "a reason with the name of a medicine": (
        "No driving while taking oxycodone.",
        "Oxycodone makes you sleepy, so do not drive while you are taking it.",
        "Oxycodone makes you sleepy, so drive slowly while you are taking it."),
    "a sign with a not in it": (
        "Call the clinic for unexplained bruising, bleeding gums, or black stool.",
        "Call the clinic if you have bruises you cannot explain, bleeding gums, or black poop.",
        "Call the clinic if you have bruises you cannot explain, or bleeding gums."),
    "nobody": (
        "No smoking near the oxygen.",
        "Nobody should smoke near the oxygen.",
        "You can smoke near the oxygen."),
    "two visits in one sentence": (
        "Follow up with cardiology in 2 weeks and with your primary care doctor in 1 week.",
        "See your family doctor in one week and the heart doctor in two weeks.",
        "See your family doctor in two weeks and the heart doctor in one week."),
    "a date": (
        "Resume warfarin on January 12.",
        "Start taking warfarin again on January 12.",
        "Start taking warfarin again on January 22."),
    "until they have seen you": (
        "No lifting over 10 pounds until follow-up.",
        "Do not lift more than 10 pounds until we see you again.",
        "Do not lift more than 10 pounds."),
    "nothing by another word": (
        "Do not put anything in the vagina for 6 weeks.",
        "Put nothing in your vagina for 6 weeks.",
        "Put nothing in your vagina for 2 weeks."),
    "every item of a ban": (
        "No potassium supplements or salt substitutes.",
        "Do not use potassium supplements or salt substitutes.",
        "Do not use salt substitutes."),
    "at that visit": (
        "Follow up with your surgeon in 10 days. Staples will be removed at that visit.",
        "See your surgeon in 10 days. Your staples come out at that visit.",
        "See your surgeon in 20 days. Your staples come out at that visit."),
    "come back to the emergency room": (
        "Return to ED for chest pain.",
        "Come back to the emergency room if your chest hurts.",
        "Call the clinic if your chest hurts."),
    "call the clinic, and not just the first half": (
        "Call the anticoagulation clinic for any missed warfarin dose.",
        "If you miss a dose of warfarin, call the blood thinner clinic.",
        "If you miss a dose of warfarin, do not worry."),
    "a trough is a blood test": (
        "Vancomycin trough on Thursday before the dose.",
        "Get a blood test on Thursday before your vancomycin dose.",
        "Get a blood test on Tuesday before your vancomycin dose."),
}


def complaints(original: str, rewrite: str) -> list[str]:
    return [item.message() for item in diff(extract(f"- {original}"), extract(f"- {rewrite}")).errors]


@pytest.mark.parametrize("note,plain,wrong", ROWS.values(), ids=ROWS)
def test_other_words_are_fine_and_another_order_is_not(note, plain, wrong):
    assert complaints(note, plain) == []
    assert complaints(note, wrong), wrong


def test_in_one_week_is_a_date_and_not_a_pace():
    assert complaints("Call for weight gain over 5 pounds in one week.", "Call if you gain more than 5 pounds a week.") == []
    assert complaints("See the surgeon in 1 week.", "See the surgeon in one week.") == []
    assert complaints("See the surgeon in 1 week.", "See the surgeon once a week.")


def test_until_then_is_no_second_step():
    (line,) = extract("- Use bacitracin twice a day until then.").lines
    assert line.text == "Use bacitracin twice a day until then."


def medicines(text: str) -> dict:
    return {m.name: (m.dose, m.unit, m.frequency) for m in extract(f"- {text}").medications}


def test_what_is_read():
    """Where both readings would have to miss the same thing for a complaint to fail, ask the first one alone."""
    assert medicines("Fluconazole 150 mg PO twice weekly.") == {"fluconazole": (150.0, "mg", "2 times weekly")}
    assert medicines("Fluticasone-salmeterol 250/50 mcg, 1 puff BID.")["fluticasone-salmeterol"][:2] == (1.0, "puff")
    assert medicines("Ondansetron 4 mg PO q8h. Take it if needed.")["ondansetron"][2] == "every 8 hours as needed"
    assert medicines("Oxycodone 5 mg PO q6h. Call the clinic if needed.")["oxycodone"][2] == "every 6 hours"
    for it in ("it", "prednisone"):
        assert medicines(f"Prednisone 40 mg PO QD. Take {it} with food if you feel sick.")["prednisone"][2] == "once daily"
    assert medicines("Lisinopril increased from 10 mg to 20 mg PO QD.") == {"lisinopril": (20.0, "mg", "once daily")}
    assert medicines("Your lisinopril goes up from 10 mg. You now take 20 mg once a day.")["lisinopril"][0] == 20.0
    (visit, strips) = extract("- See your surgeon in 10 days. Your primary care doctor will see you at that visit.").follow_ups
    assert (visit.within_days, strips.within_days) == (10, 10)
    assert extract("- See your surgeon after 10 days.").follow_ups[0].within_days == 10
    assert medicines("Adalimumab 40 mg SC every 2 weeks.")["adalimumab"][2] == "every 2 weeks"
    assert medicines("Acyclovir 800 mg five times a day.")["acyclovir"][2] == "5 times daily"
    (metformin,) = extract("- Metformin 500 mg BID. Do not double a missed dose.").medications
    assert metformin.hold_rule == "do not double a missed dose"
    (amoxicillin,) = extract("- Amoxicillin 500 mg TID x 10 days, finish all of it.").medications
    assert (amoxicillin.duration_days, amoxicillin.duration_note) == (10, "until finished")


def test_more_and_less_than_the_note_asks_for():
    ask, run = "- Call the clinic for chest pain.", "- Call 911 for chest pain."
    assert "That is more than the original asks for." in diff(extract(ask), extract(run)).errors[0].message()
    assert "That is less than the original asks for." in diff(extract(run), extract(ask)).errors[0].message()


def test_an_empty_plain_version():
    """Three lines that fit none of the four kinds, and nothing in their place."""
    note = "- Weigh yourself each morning.\n- Bring your log to the visit.\n- Sleep on your back."
    assert len(diff(extract(note), extract("")).omissions) == 3


def test_a_long_list_takes_no_longer():
    """24 foods took 20 seconds, twice as long with each food more."""
    began = time.perf_counter()
    for word in ("or", "and"):
        extract(f"- Avoid {', '.join(f'food{chr(97 + n)}' for n in range(26))} {word} nuts.")
    assert time.perf_counter() - began < 5


def test_stop_this_and_start_that():
    """Two orders, and only the first one is a ban."""
    found = extract("- Stop lisinopril 10 mg daily and start losartan 50 mg daily.")
    assert [med.name for med in found.medications] == ["losartan"]
    assert [ban.activity for ban in found.restrictions] == ["taking lisinopril"]


def test_two_medicines_on_a_line_share_no_dose():
    found = medicines("Furosemide is your water pill and lisinopril is for your blood pressure. Take 20 mg once a day.")
    assert all(dose is None for dose, _, _ in found.values()), found


def test_what_tells_the_patient_nothing_to_do():
    note = "You were treated for a clot in your lung."
    assert complaints(note, f"{note} We call that a pulmonary embolism.") == []
    (sign,) = extract("- Call this number right away if you have a fever over 101 F.").red_flags
    assert sign.action == "call urgently", "and this does ask for a call"
    order = "Use the breathing device 10 times every hour while you are awake."
    assert complaints(order, f"Helping your lungs. {order}") == []


def test_a_side_that_another_sentence_names():
    note = "- The vein was taken from your left leg.\n- Elevate the harvest leg when seated."
    plain = "- The vein was taken from your left leg.\n- Raise your left leg when you sit."
    assert diff(extract(note), extract(plain)).errors == []
    assert diff(extract(note), extract(plain.replace("Raise your left", "Raise your right"))).errors


def test_how_many_tablets_matters_without_a_name_too():
    assert complaints("Take 1 tablet 60 minutes before the scan.", "Take the tablets 60 minutes before the scan.") == [
        '"1 tablet" is gone from "Take 1 tablet 60 minutes before the scan."']


def test_half_a_sentence_is_no_proof_of_the_other_half():
    note, plain = ((ROOT / "data" / folder / "afib-warfarin.txt").read_text(encoding="utf-8") for folder in ("notes", "rewrites"))
    cut = plain.replace("If you miss a dose of warfarin, call the blood thinner clinic.", "If you miss a dose of warfarin.")
    assert cut != plain and [item.message() for item in diff(extract(note), extract(cut)).errors] == [
        'The rewrite has nothing like "Call the anticoagulation clinic for any missed warfarin dose."']


@pytest.mark.parametrize("one,other", [("miss", "missed"), ("abscess", "abscesses"), ("dress", "dressed"), ("walk", "walking")])
def test_one_word_in_two_forms(one, other):
    assert words_in(one) == words_in(other)


def test_a_second_order_stays_its_own():
    """"For 3 weeks" belongs to the Sundays."""
    (warfarin,) = extract("- Warfarin 5 mg once a day. Take 10 mg on Sundays for 3 weeks.").medications
    assert (warfarin.dose, warfarin.duration_days) == (5.0, None)


def test_a_limit_is_not_a_dose():
    (oxycodone,) = extract("- Oxycodone 5 mg every 6 hours as needed, max 30 mg per day.").medications
    assert oxycodone.amounts == {("", (5.0, None, "mg"))}
