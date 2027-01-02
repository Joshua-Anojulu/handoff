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
    "check BMs": "check blood sugar", "FBC and TFTs": "full blood count and thyroid blood test", "no BLT": "no bending, lifting or twisting",
    "OOB with HHA": "out of bed with home health aide", "DSN or PHN": "diabetes nurse or public health nurse", "RTED": "return to the emergency room",
    "r/v at OPD": "review at outpatient clinic", "OPD 6/52": "outpatient clinic in 6 weeks", "surg clinic": "surgery clinic", "NPO after MN": "nothing by mouth after midnight",
    "nil by mouth": "nothing by mouth", "nil sedatives": "no sedatives", "mod/lg": "moderate or large", "anaphylaxis 2/2 shrimp": "anaphylaxis due to shrimp",
    # medicines cut short
    "metop, metop succ or metop tart": "metoprolol, metoprolol succinate or metoprolol tartrate", "atorva or rosuva": "atorvastatin or rosuvastatin",
    "azithro or doxy 100": "azithromycin or doxycycline 100", "81 + clopi": "81 and clopidogrel", "spiro 25, furo 40, amlo 5": "spironolactone 25, furosemide 40, amlodipine 5",
    "oxy 5 or gaba 300": "oxycodone 5 or gabapentin 300", "bup/nal": "buprenorphine-naloxone", "chlorhex": "chlorhexidine", "Duonebs": "DuoNeb",
    # the time on the clock, and days
    "half past nine in the morning": "9:30 AM", "a quarter to 3 in the afternoon": "2:45 PM", "at 4 in the afternoon": "at 4 PM", "at 10 at night": "at 10 PM",
    "at 1 at night": "at 1 AM", "Tues 0900": "Tuesday 9 AM", "Monday 2/2": "Monday February 2", "the 3rd of June": "June 3", "q Fri": "every Friday",
    "Wednesdays": "every Wednesday", "Monday to Friday": "weekdays", "Mon + Thu": "Mondays and Thursdays", "one day a week": "once a week",
    "in a day and night": "in 24 hours", "in an hour or less": "within 1 hour", "come back in a week": "come back in 1 week", "a full week": "a week",
    "every 3 or 4 days": "every 3 to 4 days", "6-hourly": "every 6 hours", "no sooner than 36 hours": "at least 36 hours", "no longer than 3 weeks": "for at most 3 weeks",
    "no alcohol until 3 days after it": "no alcohol for 3 days after it", "twice a day every day": "twice a day", "just one time": "one dose", "even just one time": "even just one time",
    "vomiting x2": "vomiting 2 times", "repeat x1": "repeat once", "twice.": "2 times.",
    "1 puff in the morning and 1 puff in the evening": "1 puff twice a day",
    # how much
    "5 mg -> 10 mg": "from 5 mg to 10 mg", "40 mg -> 30 mg -> 20 mg": "40 mg, then 30 mg, then 20 mg", "100 unit/mL (3 mL)": "100 unit/mL",
    "10-10 tablets": "10/10 tablets", "8-2 mg": "8/2 mg", "5-10 mg": "5-10 mg", "max 4/d": "max 4 per day", "1/8 of an inch": "1/8 inch",
    "a temp of 38.5": "a temperature of 38.5 C", "blood sugar is below 70": "blood sugar below 70", "stay at 2,000 mg a day or less": "do not take more than 2,000 mg a day",
    # in other words
    "then off": "then stop", "not to be restarted": "do not restart", "start it again": "restart it", "take no ibuprofen": "do not take any ibuprofen",
    "eat or drink nothing": "do not eat or drink anything", "drink nothing but water": "drink nothing but water", "threw it up": "vomit", "been sick 3 times": "vomiting 3 times",
    "bread and milk are off limits": "avoid bread and milk", "nothing changes with your insulin": "keep taking your insulin", "test your blood": "do a blood test",
    "leave 5 minutes between": "wait 5 minutes between", "take another one after 8 hours": "take it every 8 hours", "refills: 0": "no refills",
    "put ice on it for 20 minutes, then take it off for 40 minutes": "put ice on it, 20 minutes on, 40 minutes off", "the cut turns red": "the cut redness",
    # so many hours between two doses
    "wait at least 6 hours before you take another one": "you can do this every 6 hours", "leave 4 hours between the two doses": "you can do this every 4 hours",
    "do not take another dose for 6 hours": "you can do this every 6 hours", "at least 4 hrs apart": "every 4 hours", "keep it 4 hours apart from iron": "keep it 4 hours apart from iron",
    "take one more 2 hours later": "repeat once in 2 hours",
    # hours and days
    "open 9-11 AM": "open from 9 AM to 11 AM", "open 11-1 PM": "open from 11 AM to 1 PM", "from 10 to 12 in the morning": "from 10 AM to 12 PM",
    "between 2 and 4 in the afternoon": "from 2 PM to 4 PM", "at 5 and 10 PM": "at 5 and 10 PM", "take 10 to 12 in the morning": "take 10 to 12 in the morning",
    "from 9 at night to 7 in the morning": "from 9 PM to 7 AM", "at ten to eight in the morning": "at 7:50 AM",
    "ultrasound 02/11.": "ultrasound February 11.", "bring it to 05/04 visit": "bring it to May 4 visit", "on Tue 09/21": "on Tue September 21",
    "resume it 04/18 PM if it is dry": "resume it on the evening of April 18 if it is dry", "blood pressure 120/80": "blood pressure 120/80",
    "an hour before the scan": "1 hour before the scan", "a week after surgery": "1 week after surgery", "three times a day before meals": "three times a day before meals",
    "white pill AM, yellow pill PM": "white pill in the morning, yellow pill in the evening", "tomorrow AM": "tomorrow morning", "50 min of each h": "50 minutes of each hour",
    "the same from week to week": "the same every week", "about the same from day to day": "about the same",
    # odds and ends
    "US renal": "ultrasound renal", "call the PD RN": "call the dialysis RN", "staples x 6": "6 staples", "a knee brace, L.": "a left knee brace.",
    "the pens you have not opened yet": "the pens unopened", "hold it in place": "secure it", "until GI clears": "until the stomach doctor says it is okay",
    "one 325 mg iron pill": "one 325 mg ferrous sulfate pill", "leave OTA": "leave open to air", "with OJ": "with orange juice",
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
    "Labs 3/7.",                          # March 7, or in 3 days
    "Stop after 3/7.",
    "Seen on 14/25.",                     # no day at all
    "Start 5/20 mg of benazepril.",       # two strengths
    "Cut the dose by half or by 2/3.",
    "Effexor XR 75 mg daily.",            # no x-ray
    "Metformin ER 500 mg daily.",         # no emergency room
    "Take 1 Augmentin BID.",              # not August 1
    "Flush PEG with 30 mL of water.",     # the tube, and not the powder
    "Take 2 doses 1 week apart.",         # no double dose
    "Aim for 95 and below 140.",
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
    # days in figures
    ("Resume Eliquis on 3/7.", "Resume Eliquis on March 7."),
    ("Resume 1/12/27.", "Resume January 12."),
    ("Start 1/2 tablet on 1/2.", "Start half tablet on January 2."),
    ("Amox 500 mg TDS 5/7.", "Amox 500 mg TID for 5 days."),
    ("GP in 2/52, nocte until 1/12.", "GP in 2 weeks, at bedtime until December 1."),
    ("Clexane 40 mg for 28/7.", "Clexane 40 mg for 28 days."),
    ("Aug 3 or 3 August, and 3 Septra.", "Aug 3 or August 3, and 3 Septra."),
    # where to go
    ("CP -> ED.", "Chest pain: go to the emergency room."),
    ("To nearest ER if SOB.", "To nearest emergency room if shortness of breath."),
    ("Repeat XR in 6 wks.", "Repeat x-ray in 6 weeks."),
    ("PT/INR on Monday.", "INR blood test on Monday."),
    # one order in two ways
    ("Call if T is 101 F or higher.", "Call if temperature is at or above 101 F."),
    ("Call for SBP 90 or less.", "Call for top number of your blood pressure at or below 90."),
    ("Lift no more than 10 lb.", "Do not lift more than 10 lb."),
    ("Hold it for 5 days before surgery.", "Hold it 5 days before surgery."),
    ("Do not take it for 2 days after the scan.", "Do not take it 2 days after the scan."),
    ("Call if your sugar is below 70.", "Call if your blood sugar below 70."),
    ("Do not take it if your pulse is below 50.", "Skip it if your pulse is below 50."),
    ("If your pulse is below 50, do not take it.", "If your pulse is below 50, skip it."),
    ("Do not take ibuprofen if you bleed.", "Do not take ibuprofen if you bleed."),
    ("Spray Flonase twice in each nostril.", "Use Flonase 2 sprays in each nostril."),
    ("Take 2 doses if you miss one.", "Double the dose if you miss one."),
    ("Advised not to drive.", "Do not drive."),
    ("ER: chest pain.", "Go to the emergency room for chest pain."),
    ("Call the office: fever over 101 F.", "Call the office for fever over 101 F."),
    ("Numb foot: 911.", "Numb foot: call 911."),
    ("Cards 4 wks.", "Cardiology in 4 weeks."),
    ("Stop enoxaparin once the INR is above 2.", "Keep taking enoxaparin until the INR is above 2."),
    ("Lifting restriction: 10 lb.", "Do not lift more than 10 lb."),
    ("From then on it is 5 mg.", "Then 5 mg."),
    ("25 mg for the first 2 weeks and 50 mg for the 2 weeks after that.", "25 mg for the first 2 weeks, then 50 mg for 2 weeks."),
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
