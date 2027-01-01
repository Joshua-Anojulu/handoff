"""Shorthand: what it stands for, what stays as it is, and that two ways to write an order are one order."""
from __future__ import annotations

import pytest

from core.diff import diff
from core.extract import extract
from core.shorthand import written_out


def complaints(original: str, rewrite: str) -> list[str]:
    return [item.message() for item in diff(extract(f"- {original}"), extract(f"- {rewrite}")).errors]


STANDS_FOR = {
    # how often
    "q6h": "every 6 hours", "q4-6h": "every 4 to 6 hours", "q 30 min": "every 30 minutes", "q72h": "every 3 days",
    "q24h": "every day", "q48h": "every other day", "QOD": "every other day", "q7d": "every 7 days", "q2wks": "every 2 weeks",
    "q3mo": "every 3 months", "q day": "every day", "q week": "every week", "q month": "every month", "qAM": "every morning",
    "qPM": "every evening", "q Sunday AM": "every Sunday morning", "q Mon": "every Monday",
    "2x/wk": "2 times a week", "3x daily": "3 times a day", "x2/day": "2 times a day", "twice-a-day": "twice a day",
    "this AM": "this morning", "AM dose": "morning dose", "PM insulin": "evening insulin",
    "Mon/Wed/Fri": "Mondays and Wednesdays and Fridays", "Tue, Thu and Sat": "Tuesdays and Thursdays and Saturdays",
    "MWF": "Mondays and Wednesdays and Fridays", "TTS": "Tuesdays and Thursdays and Saturdays",
    "ATC": "around the clock", "TDS 5/7": "TID for 5 days", "BD in 1/52": "BID in 1 week", "QDS": "QID",
    "nocte": "at bedtime", "mane": "every morning", "AC & HS": "before meals and at bedtime",
    # how long, and until when
    "x7d": "for 7 days", "x 2-4 wks": "for 2 to 4 weeks", "x1 wk": "for 1 week", "for a week": "for 1 week",
    "2 wks max": "for at most 2 weeks", "x1": "one dose", "14 days on, 7 days off": "for 14 days, then none for 7 days",
    "resume 1/2": "resume January 2", "until 12/24/26": "until December 24", "thru 18 Jun": "thru Jun 18",
    "40 mg x3d, 30 mg x3d": "40 mg for 3 days, then 30 mg for 3 days",
    "40 mg x 3 d \u2192 30 mg x 3 d \u2192 off": "40 mg for 3 days, then 30 mg for 3 days, then stop",
    # numbers and signs
    "1/2 tab": "half tablet", "start 1/2 tab": "start half tablet", "one-half of a tablet": "half tablet",
    "1 1/2 tabs": "1.5 tablets", "one and a half tablets": "1.5 tablets", "twenty-five": "25", "fifteen minutes": "15 minutes",
    "half an hour": "30 minutes", "112mcg": "112 mcg", "a 5,000-unit dose": "a 5,000 unit dose", "8 u": "8 units",
    "T >101.5F": "temperature over 101.5 F", "SBP <90": "top number of your blood pressure below 90",
    "BS >=250": "blood sugar at or above 250", "HR <= 50": "heart rate at or below 50", "100.4\u00b0F": "100.4 F",
    "2 g/day": "2 g per day", "30 mL/24h": "30 mL in 24 hours", "3 lb/wk": "3 lb per week", "mL/hr": "mL per hour",
    "mL/min": "mL per minute", "15 mg/kg/dose (160 mg)": "160 mg", "160 mg (15 mg/kg/dose)": "160 mg",
    "rash \u2192 stop": "rash: stop", "CP -> ED": "chest pain: go to the emergency room", "CP \u2192 911": "chest pain: call 911",
    "\u2191 gradually": "increase gradually", "\u2193 slowly": "decrease slowly", "\u2191 pain": "more pain",
    "\u2193 vision": "less vision", "salt + water": "salt and water", "salt & water": "salt and water",
    # words
    "10 units SC AC": "10 units under the skin before meals", "40 mg TID PC": "40 mg TID after meals",
    "30 min ac breakfast": "30 minutes before breakfast", "empty stomach": "on an empty stomach",
    "2 gtts OS": "2 gtts in the left eye", "4 drops AU": "4 drops in each ear", "1 drop OD": "1 drop in the right eye",
    "R arm": "right arm", "LLE": "left leg", "RLE": "right leg", "2 caps": "2 capsules", "1 cap": "1 capsule", "i-ii tabs": "1-2 tablets",
    "the 1st dose": "the first dose", "the 2nd dose": "the second dose", "NTE 8": "max 8",
    "CP or SOB": "chest pain or shortness of breath", "N/V": "nausea or vomiting", "APAP 500 mg": "acetaminophen 500 mg",
    "w/ food": "with food", "w/o food": "without food", "w/in 2 h": "within 2 hours", "f/u in clinic": "follow up in clinic",
    "s/p surgery": "after surgery", "h/o falls": "history of falls", "d/t pain": "due to pain", "b/c of it": "because of it",
    "s/s of infection": "signs of infection", "if sx persist": "if symptoms persist", "sz": "seizure", "tx": "treatment",
    "abd pain": "abdominal pain", "outpt": "outpatient", "wts": "weights", "wt": "weight", "temp": "temperature", "meds": "medicines",
    "med": "medicine", "abx": "antibiotics", "EtOH": "alcohol", "mag ox": "magnesium oxide", "pelvic rest": "no sex and nothing in the vagina",
    "HOB": "head of the bed", "XL extended-release": "XL ER", "other insulins": "other insulin", "appt": "appointment",
    "2 L NC": "2 liters per minute through the tube in your nose", "O2": "oxygen", "SpO2": "oxygen level", "L&D": "labor and delivery",
    "call ortho": "call orthopedics", "D/C Zocor, start Crestor": "stop taking Zocor, start Crestor", "d/c metformin": "stop taking metformin",
    "take 2 doses at once": "double the dose at once",
    # names, one after the other
    "ASA, HCTZ, NTG, KCl, CaCO3, MgOx, FeSO4, MVI, MTX": "aspirin, hydrochlorothiazide, nitroglycerin, potassium chloride, "
        "calcium carbonate, magnesium oxide, ferrous sulfate, multivitamin, methotrexate",
    "TMP-SMX or Amox-clav or PEG 3350": "trimethoprim-sulfamethoxazole or amoxicillin-clavulanate or polyethylene glycol",
    "Polyethylene glycol 3350, NPH insulin, vit D, Pred 20 mg": "polyethylene glycol, NPH, vitamin D, prednisone 20 mg",
    "see neuro, onc, pulm, cards, endo, peds": "see neurology, oncology, pulmonology, cardiology, endocrinology, pediatrics",
    "see uro, nephro, rheum, derm, heme, GI clinic": "see urology, nephrology, rheumatology, dermatology, hematology, gastroenterology clinic",
    "the HF clinic or MFM": "the heart failure clinic or high-risk pregnancy clinic", "HD, XR and CXR": "dialysis, x-ray and chest x-ray",
    "AMS, N/V/D, no BM": "confusion, nausea, vomiting or diarrhea, no bowel movement", "UOP": "urine output", "BP and HR": "blood pressure and heart rate",
    "WBAT": "put as much weight on it as is comfortable", "NWB": "no weight bearing", "ROM": "range of motion",
    "DSD or ABD pad": "dry sterile dressing or thick pad", "RTC": "return to clinic", "RTW": "return to work", "at HS": "at bedtime",
    "RUE and LUE": "right arm and left arm", "K and Cr": "potassium and creatinine", "EGD": "upper endoscopy", "Na": "sodium",
    "NS": "normal saline", "TD": "on the skin", "the Pt": "the patient", "a BMP": "a BMP blood test", "2 BMs": "2 bowel movements",
}


@pytest.mark.parametrize("short,long", STANDS_FOR.items())
def test_what_it_stands_for(short, long):
    assert written_out(f"so {short}") == f"so {long}"


@pytest.mark.parametrize("sentence", [
    "D/C medicines: aspirin 81 mg.",      # stop it, or go home with it
    "D/C home with your sister.",
    "PT twice a week.",                   # physical therapy, or the patient, or a blood test
    "Ratio 1/2/3, and oxycodone 5/325.",
    "MS Contin 15 mg.",
    "Apply to AS.",                       # the left ear only right behind the drops
    "Stand up, sit down, and walk.",
    "1 cap of powder in water.",          # the cap of the bottle
    "Use a T-shirt.",
    "Vitamin K 5 mg.",                    # no potassium
    "I am fine at 8 am.",
])
def test_what_could_be_two_things_stays(sentence):
    assert written_out(sentence) == sentence


@pytest.mark.parametrize("line,written", [
    ("F/u cardiology 2 wks, PCP 1 wk.", "Follow up cardiology in 2 weeks, PCP in 1 week."),
    ("INR tomorrow.", "INR blood test tomorrow."),
    ("STOP: aspirin.", "Stop taking aspirin."),
    ("START: aspirin 81 mg.", "Take aspirin 81 mg."),
    ("STOP KCl 20 mEq daily.", "Stop taking potassium chloride 20 mEq daily."),
    # the long sentences of a letter to a colleague
    ("The patient should avoid alcohol.", "Avoid alcohol."),
    ("Pt was instructed to walk daily.", "Walk daily."),
    ("The patient may not drive.", "Do not drive."),
    ("The patient was told not to drive.", "Do not drive."),
    ("The patient should be seen in 2 weeks.", "The patient should be seen in 2 weeks."),
    ("Metformin should be held for 48 hours.", "Hold Metformin for 48 hours."),
    ("Take it at night, and grapefruit juice should be avoided.", "Take it at night, and avoid grapefruit juice."),
    ("Bisacodyl 5 mg once daily and held if diarrhea develops.", "Bisacodyl 5 mg once daily and hold the dose if diarrhea develops."),
    ("You can drive again only after your doctor says so.", "Do not drive until your doctor says so."),
    ("You can use it every 4 hours, only when you need it.", "You can use it every 4 hours, only when you need it."),
    ("Call for BP over 160 over 100.", "Call for blood pressure over 160/100."),
    ("Staples out POD 14.", "Staples out 14 days after surgery."),
    ("Fasting glucose every morning.", "Before eating glucose every morning."),
])
def test_what_a_line_begins_with(line, written):
    assert written_out(line) == written


def test_a_sentence_stays_a_sentence():
    """It is split at the same places afterwards, so it has to begin and end like one."""
    assert written_out("HA lasting 3d.") == "Headache lasting 3 days."
    text = "- Take qAM. Call if T >101F. F/u in 2 wks.\n- D/C home."
    assert [line.text for line in extract(text).lines] == [
        "Take every morning.", "Call if temperature over 101 F.", "Follow up in 2 weeks.", "D/C home."]


@pytest.mark.parametrize("note,plain,wrong", [
    ("Furosemide 40 mg tabs, 2 tabs PO qAM.",
     "Every morning, take two furosemide tablets by mouth (40 mg each, 80 mg in all).",
     "Every morning, take two furosemide tablets by mouth (20 mg each, 40 mg in all)."),
    ("Cephalexin 500mg cap QID x10d.",
     "Take one 500-milligram cephalexin capsule four times a day for ten days.",
     "Take one 500-milligram cephalexin capsule four times a day for five days."),
    ("Enoxaparin 40 mg SQ daily x4 wks.",
     "Give yourself a shot of enoxaparin under the skin once a day for 4 weeks. Each shot is 40 mg.",
     "Give yourself a shot of enoxaparin under the skin once a day for 4 weeks. Each shot is 60 mg."),
    ("Prednisolone acetate 1% 1 gtt OS QID.",
     "Put one drop of prednisolone acetate 1% in your left eye four times a day.",
     "Put one drop of prednisolone acetate 1% in your right eye four times a day."),
    ("Methotrexate 15 mg PO q week.",
     "Once a week, take 15 mg of methotrexate by mouth.",
     "Once a day, take 15 mg of methotrexate by mouth."),
    ("NTG 0.4 mg SL q5min PRN CP, max 3 tabs.",
     "If you have chest pain, let one nitroglycerin tablet (0.4 mg) melt under your tongue. You may do this again every "
     "5 minutes, up to 3 tablets in all.",
     "If you have chest pain, let one nitroglycerin tablet (0.4 mg) melt under your tongue. You may do this again every "
     "5 minutes."),
    ("Warfarin 5 mg Mon/Wed/Fri, 2.5 mg all other days.",
     "Warfarin: take 5 mg on Mondays, Wednesdays and Fridays, and 2.5 mg on all other days.",
     "Warfarin: take 5 mg on Mondays, Wednesdays and Fridays, and 5 mg on all other days."),
    ("Call for T >101F, N/V or drain output >50 mL/24h.",
     "Call us if your temperature is over 101 F, if you feel sick to your stomach or throw up, or if more than 50 mL comes out "
     "of the drain in 24 hours.",
     "Call us if your temperature is over 101 F, if you feel sick to your stomach or throw up, or if more than 500 mL comes out "
     "of the drain in 24 hours."),
    ("Hold metoprolol if SBP <100 or HR <55.",
     "Skip your metoprolol if the top number of your blood pressure is below 100 or your heart rate is below 55.",
     "Skip your metoprolol if the top number of your blood pressure is below 100 or your heart rate is above 55."),
    ("Insulin lispro 6 units SC TID AC, hold if not eating.",
     "Three times a day before meals, inject 6 units of insulin lispro under the skin. If you are not eating, skip that dose.",
     "Three times a day after meals, inject 6 units of insulin lispro under the skin. If you are not eating, skip that dose."),
])
def test_one_order_in_two_ways(note, plain, wrong):
    """Neither way round is there anything to complain about, until one thing is wrong."""
    assert complaints(note, plain) == []
    assert complaints(note, wrong), wrong


def test_a_complaint_quotes_the_note_as_it_was():
    note = "- Call 911 for CP >15 min.\n- Weigh yourself qAM."
    result = diff(extract(note), extract("- Call 911 for chest pain that lasts over 50 minutes."))
    for item in result.errors:
        assert item.was_span in note, item
    assert 'The rewrite has nothing like "Weigh yourself qAM."' in [item.message() for item in result.errors]
