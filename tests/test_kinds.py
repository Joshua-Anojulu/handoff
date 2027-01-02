"""Things that come in kinds: which fruit, which finger, which clinic. Both texts have to name the same one."""
from __future__ import annotations

import pytest

from core.diff import diff
from core.extract import extract

# A plain sentence, and what may stand in it. Every one of them in place of the one before it has to be noticed.
SENTENCES = {
    "Have your {} test at the lab on Friday, before you eat.":
        "INR, blood sugar, blood count, kidney function, thyroid, potassium, cholesterol, liver function",
    "Put an ice pack on your {} for 20 minutes, 3 times a day.": "knee, hip, ankle, shoulder, elbow, wrist, calf, heel, neck, jaw, thigh, groin, chest, belly",
    "Give yourself the shot in your {} at the same time every evening.": "thigh, arm, belly",
    "Put 2 of the drops in your sore {} before you go to bed.": "ear, eye",
    "Use your {} whenever you get up and go out of the house.": "walker, cane, crutches, wheelchair",
    "For 2 days after your stomach surgery, have only {}.": "clear liquids, full liquids, soft food, regular food",
    "At noon, take the {} pill with a glass of water.": "blue, brown, orange, purple, green, yellow, red, pink, white, gray, peach",
    "For 3 weeks, keep the broken finger taped to your {}.": "index finger, middle finger, ring finger, little finger, thumb",
    "When you arrive at the hospital, go to the {} and show this letter.":
        "emergency room, urgent care desk, labor and delivery unit, pharmacy, outpatient entrance, front desk",
    "At the pharmacy, ask for the {} that your doctor has ordered.":
        "patch, gum, lozenge, spray, drops, cream, liquid, pill, suppository, inhaler, shot",
    "While you are taking this medicine, do not eat any {} at all.":
        "grapefruit, pineapple, bananas, apples, cranberries, prunes, spinach, kale, cheese, yogurt, eggs, peanuts, nuts, shrimp, fish, chicken, beef, pork"
        ", gluten, lactose, honey, licorice, garlic, ginger, chocolate, popcorn, beans, bread, rice, pasta, milk",
    "Rinse the feeding tube with half a cup of {} every time you use it.": "water, cola, juice, tea, coffee, broth",
    "Once the bottle is open, keep the rest of the medicine {}.": "in the fridge, in the freezer, in the cabinet, at room temperature",
    "Put the old patch in the {} where no child can get at it.": "sink, trash",
    "Clean the skin around the tube with {} every morning.": "soap, hydrogen peroxide, rubbing alcohol, salt water, iodine, bleach, vinegar",
    "If your blood sugar is over 250, check your urine for {}.": "ketones, protein",
    "When you lie on your side, sleep with a pillow {} your knees.": "between, behind, under, against",
    "When you take a shower, cover the cast with a {} bag.": "plastic, cloth, paper",
    "We will send you the results of your test by {} in 3 days.": "text message, e-mail, letter",
    "Keep your oxygen on at 2 liters a minute when you {}.": "sleep, walk, sit, climb stairs",
    "You have an appointment at the {} clinic on Monday at 9 AM.":
        "burn, skin, foot, eye, pain, sleep, memory, travel, hand, spine, breast, vein, stroke, fracture, hernia",
    "Come back in May and get your {} vaccine from the nurse.":
        "Tdap, MMR, flu, pneumonia, shingles, hepatitis B, hepatitis A, HPV, COVID, RSV, rotavirus, polio",
    "{} who live in your home have to get the scabies treatment too.": "Children, Adults, Everyone",
    "Your {} will give you the shot in your belly every evening.": "husband, wife, partner",
    "For your visit on Monday, a {} interpreter will be there with you.":
        "Spanish, French, Mandarin, Cantonese, Chinese, Vietnamese, Arabic, Russian, Korean, Portuguese, Hindi, Urdu, Somali, Polish, German, Italian",
    "On Friday the {} will take the tube out of your side.": "nurse, surgeon, therapist, pharmacist",
}
ROWS = [(sentence, kinds[i - 1], kinds[i]) for sentence, kinds in ((s, words.split(", ")) for s, words in SENTENCES.items())
        for i in range(len(kinds))]


def complaints(note: str, plain: str) -> list[str]:
    return [item.message() for item in diff(extract(f"- {note}"), extract(f"- {plain}")).errors]


@pytest.mark.parametrize("sentence, one, other", ROWS)
def test_another_one_is_noticed(sentence, one, other):
    assert complaints(sentence.format(one), sentence.format(one)) == []
    assert complaints(sentence.format(one), sentence.format(other)) != []
