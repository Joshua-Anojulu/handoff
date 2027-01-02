"""Words that must not turn into one another: opposites, and things that come in kinds.

"Face down" in one text and "face up" in the other is a mistake, whatever else the sentence says, and so is the left
ring finger for the little one. The checker can't know that by itself, so here are the lists. What stands in none of
them gets past it (see "What it can't do" in the README).
"""
from __future__ import annotations

import re

_LIMB = r"(?:arm|leg|side|eye|ear|hand|foot|knee|hip|shoulder|breast)"
_STOOL = r"(?:stools?|poops?)"
_THEY_ARE = r"\s+(?:(?:are|is|get|gets|become|becomes)\s+)?(?:too\s+)?"
_IT = r"(?:period|bleeding|labor|rash|fever|symptoms?|pain|itching|attack|headache|migraine|antibiotics?)"
_THE = r"(?:the|your|his|her)"
_A_LINE = r"(?=\s+(?:(?:the|this|that|your)\s+)?(?:\w+\s+)?(?:lines?|border|marks?)\b)"
_ALL_OF = (r"(?=\s+(?:(?:of\s+)?(?:the|your)\s+)?(?:\w+\s+)?(?:spots?|blisters?|lesions?|sores?|scabs?|stitches|staples|symptoms?"
           r"|medicines?|antibiotics?|pills?|tablets?|food|drains?))")

# Each turns an order round when it takes the place of the other. What compares with a number is an amount.
_OPPOSITES = (
    # how much, and which way
    (r"increas\w*|more|raise|extra|higher|high", r"decreas\w*|less|fewer|lower|low|reduc\w*|cut\s+down|cut\s+back"),
    (r"gain\w*|goes?\s+up|rises?|climbs?|up(?=\s+(?:by\s+)?(?:(?:over|above|more\s+than)\s+)?\d)",
     r"los(?:e|es|ing)|goes?\s+down|(?:drops?|falls?)(?=\s+(?:by|to)\b)|down(?=\s+(?:by\s+)?(?:(?:over|above|more\s+than)\s+)?\d)"),
    (r"highest", r"lowest"),
    (r"consistent|steady|same\s+amount", r"(?:smaller|larger|bigger|greater|lower|higher)\s+amounts?"),
    (r"light(?=\s+(?:\w+\s+)?(?:bleeding|spotting|flow|period))|spotting|a\s+little\s+(?:bleeding|blood)",
     r"heavy(?=\s+(?:\w+\s+)?(?:bleeding|flow|period))|bleed\w*\s+heavily|a\s+lot\s+of\s+(?:bleeding|blood)"),
    (rf"all{_ALL_OF}", r"(?:some|most|half)\s+of\s+(?:the|your)"),
    (rf"(?:both|each|either)\s+(?:{_LIMB[3:-1]}|nostril)s?", rf"(?:only\s+)?one\s+(?:{_LIMB[3:-1]}|nostril)"),
    # stop and go
    (r"hold|stop|pause|skip|quit",
     r"continue|resume|start|begin|keep\s+(?:taking|using|doing|giving|(?:it\s+|(?:the|your)\s+(?:\w+\s+){1,2})?going)"),
    (rf"{_IT}\s+(?:starts?|begins?)", rf"{_IT}\s+(?:ends?|stops?|is\s+(?:over|gone)|goes\s+away)"),
    (r"(?:light|modified|desk|limited|restricted|easy)\s+(?:duty|duties|work|jobs?|tasks?)",
     r"(?:full|regular|normal|usual|heavy)\s+(?:duty|duties|work)"),
    (r"same\s+day", r"same\s+(?:week|month)"),
    # how to take it
    (r"swallow\w*(?:\s+[\w-]+){0,3}\s+whole",
     r"(?:crush|chew|open|split|break|cut)(?=\s+(?:(?:the|your|this|these)\s+)?(?:it|them|tablets?|capsules?|pills?)\b)"),
    (r"empty\s+stomach", r"with\s+(?:food|meals?|something\s+to\s+eat)"),
    (r"spit\w*", r"swallow\w*(?!(?:\s+[\w-]+){0,3}\s+whole)"),
    (rf"under\s+(?:{_THE}\s+)?tongue", rf"on(?:\s+top\s+of)?\s+(?:{_THE}\s+)?tongue"),
    (r"breath\w*(?:\s+(?:\w+\s+){0,3}?|\s+)in|inhal(?:e|es|ing|ation)",
     r"breath\w*(?:\s+(?:\w+\s+){0,3}?|\s+)out|exhal(?:e|es|ing|ation)"),
    (r"roll\w*", r"shak(?:e|es|ing)"),
    (r"regular(?=\s+(?:soda|pop|cola|soft\s+drink))", r"(?:diet|sugar-free)(?=\s+(?:soda|pop|cola|soft\s+drink))"),
    # what to do with a bandage, a drain or a cut
    (r"ice|cold|cool", r"heat|heating|hot|warm"),
    (r"open|uncover\w*|unclamp\w*", r"closed?|cover\w*|clamp\w*"),
    (r"loose\w*", r"tight\w*"),
    (r"moist\w*|damp|wet", r"dry"),
    (r"thin(?=\s+(?:layer|coat|film))", r"thick(?=\s+(?:layer|coat|film))"),
    (r"shiny", r"dull"),
    (r"front\s+to\s+back", r"back\s+to\s+front"),
    (r"discard\w*|dump\w*", r"freeze|save|store"),
    (r"remove|off(?=\s+(?:at|before|when|for)\b)|out(?=\s+(?:at|before|when|for)\b)",
     rf"put\s+(?:on|in)(?=\s+{_THE}\b)|put(?:\s+[\w'-]+){{1,4}}?\s+(?:back\s+)?(?:on|in)"
     r"(?=\s+(?:at|before|when|for|every|each|the\s+(?:morning|evening))\b|\s*(?:[.,;]|$))"),
    (r"absorbable|dissolv(?:e|es|able|ing)(?=[^.;]*\b(?:stitches|sutures)\b)"
     r"|(?:stitches|sutures)[^.;]*?\b(?:dissolve|melt|(?:fall\s+out|go\s+away|come\s+out)\s+(?:by|on)\b)",
     r"(?:stitches|sutures)[^.;]*?\b(?:taken\s+out|removed|remove)"),
    (rf"(?:beyond|past|outside(?:\s+of)?|over|across){_A_LINE}", rf"(?:inside|within){_A_LINE}"),
    (r"(?:new|different|another)\s+(?:spot|place|site|area)", r"same\s+(?:spot|place|site|area)"),
    # how to sit, lie and stand, and on which side
    (r"lie|lying|flat", r"sit|sitting|upright"),
    (r"supine|(?:flat\s+)?on\s+(?:his|her|your|their|the)\s+backs?",
     r"prone|on\s+(?:his|her|your|their|the)\s+(?:stomach|tummy|belly|front)s?"),
    (r"face[\s-]?down", r"face[\s-]?up"),
    (r"forward", r"back(?:wards?)?(?=\s*(?:[.,;]|$|and\b|while\b|when\b))"
                 rf"|(?:lean|tilt)\w*(?:\s+{_THE})?(?:\s+head)?\s+back(?:wards?)?"),
    (r"(?:rear|back)[\s-]facing|fac(?:es|e|ing)\s+(?:the\s+)?(?:rear|back)",
     r"(?:front|forward)[\s-]facing|fac(?:es|e|ing)\s+(?:the\s+)?(?:front|forward)"),
    (rf"outer|outside(?=\s+(?:of\s+)?{_THE}\b)", rf"inner|inside(?=\s+(?:of\s+)?{_THE}\b)"),
    (r"opposite|other\s+side", r"same\s+side"),
    (rf"(?:good|better|strong|stronger|healthy|unaffected|uninjured|other|opposite)\s+{_LIMB}",
     rf"(?:bad|weak|weaker|hurt|sore|painful|injured|affected|operated|operative|surgical|broken|same)\s+{_LIMB}"),
    (rf"(?:that|this|the\s+same)\s+{_LIMB}", rf"(?:the\s+)?other\s+{_LIMB}"),
    # what a sign or a test says
    (r"systolic|(?:top|upper)\s+(?:number|value|reading|pressure)", r"diastolic|(?:bottom|lower)\s+(?:number|value|reading|pressure)"),
    (r"positive", r"negative"),
    (r"abnormal", r"normal"),
    (rf"(?:loose|watery|runny)\s+(?:{_STOOL}|bowel\w*)|{_STOOL}{_THEY_ARE}(?:loose|watery|runny)|diarrhea",
     rf"hard\s+(?:{_STOOL}|bowel\w*)|{_STOOL}{_THEY_ARE}hard|constipat\w*"),
    # who calls, what to bring, what to wear
    (r"(?:will|is\s+going\s+to|are\s+going\s+to)\s+(?:call|phone|telephone|ring|contact)\s+you",
     r"^(?:please\s+)?(?:you\s+(?:need|have|will\s+need|will\s+have)\s+to\s+|you\s+(?:must|should)\s+)?"
     r"(?:call|phone|telephone|ring|contact)(?=\s+(?:the|your|our|us)\b)"),
    (r"bring", r"leave(?=[^.;]*\bat\s+home\b)"),
    (r"front[\s-]button\w*|button\w*(?=\s+(?:up|down|in|at|shirts?)\b)",
     rf"pull(?:s|ed)?(?:\s+on)?\s+over(?=\s+{_THE}\s+head)|pullovers?"),
)


def _plural(*names: str) -> dict[str, str]:
    return {name: rf"{name}s?" for name in names}


_BELLY = r"belly|abdomen|stomach|tummy"
_WHEN_YOU = r"(?:when|while)\s+(?:you(?:'re|\s+are)?\s+)?"
# Which one is it? It counts only if both texts name one of a kind.
_KINDS = (
    # blood tests
    {"INR": r"INR|clotting\s+(?:test|level)",
     "sugar": r"(?:blood\s+)?(?:sugar|glucose)(?=\s+(?:test|level|check|tested|checked|drawn))|A1c",
     "blood count": r"CBC|blood\s+count",
     "kidneys": r"BMP|CMP|creatinine|kidney\s+(?:test|function|blood\s+test)|metabolic\s+panel",
     "thyroid": r"TSH|thyroid(?=\s+(?:test|level|function))",
     "potassium": r"potassium(?=\s+(?:test|level|check|tested|checked))",
     "cholesterol": r"(?:cholesterol|lipid)(?=\s+(?:test|level|check|panel|tested|checked))",
     "liver": r"LFTs?|liver(?=\s+(?:test|function|panel))"},
    # parts of the body. An arm or a leg is none of these, because an ankle is a part of a leg
    {**_plural("knee", "hip", "ankle", "shoulder", "elbow", "wrist", "ear", "eye", "thigh", "heel", "groin", "chest", "neck", "jaw"),
     "calf": r"calf|calves", "belly": _BELLY},
    # where a shot goes
    {"thigh": r"thighs?", "arm": r"arms?", "belly": _BELLY},
    {"thumb": r"thumb", "index": r"(?:index|pointer|pointing)(?=\s+finger)", "middle": r"middle(?=\s+finger)",
     "ring": r"ring(?=\s+finger)", "little": r"(?:little|small|pinky)\s+finger|pinky"},
    # what helps with walking
    {"walker": r"walker|walking\s+frame", "cane": r"cane|walking\s+stick", "crutches": r"crutch(?:es)?", "wheelchair": r"wheelchair"},
    # what the medicine comes as, and the colour it has
    {"patch": r"patch(?:es)?", "gum": r"gum(?!s)", "lozenge": r"lozenges?", "spray": r"sprays?", "drops": r"drops?",
     "cream": r"creams?|ointments?|gels?|lotions?", "liquid": r"liquid|syrup|solution|suspension", "pill": r"pills?|tablets?|capsules?",
     "suppository": r"suppositor(?:y|ies)", "inhaler": r"inhalers?", "shot": r"shots?|injections?|inject"},
    {colour: rf"{colour}(?=\s+(?:inhaler|tablet|pill|capsule|cap|zone|one|bottle|tube))" for colour in
     ("blue", "brown", "orange", "purple", "green", "yellow", "red", "pink", "white", "gray", "peach")},
    # food and drink
    {"clear liquids": r"clear\s+(?:liquids?|fluids?)", "full liquids": r"full\s+(?:liquids?|fluids?)",
     "soft food": r"soft\s+(?:food|diet|foods)", "regular food": r"(?:regular|usual|normal)\s+(?:food|diet|foods|meals)"},
    {food: rf"{food[:-1]}(?:y|ies)" if food[-1] == "y" else rf"{food}(?:e?s)?" for food in
     ("grapefruit", "pineapple", "banana", "apple", "cranberry", "prune", "spinach", "kale", "cheese", "milk", "yogurt", "egg",
      "peanut", "nut", "shrimp", "fish", "chicken", "beef", "pork", "gluten", "lactose", "honey", "licorice", "garlic", "ginger",
      "chocolate", "popcorn", "bean", "bread", "rice", "pasta")},
    {drink: rf"(?:{words})(?![\s-]+colou?red)" for drink, words in
     {"water": "water", "cola": "cola|soda|pop", "juice": "juice", "tea": "tea", "coffee": "coffee", "broth": "broth"}.items()},
    # where it is kept, what it is washed or covered with, where the pillow goes
    {"fridge": r"refrigerat\w*|fridge", "freezer": r"freezer", "room temperature": r"room\s+temperature",
     "cabinet": r"cabinet|cupboard|drawer|closet", "sink": r"sink", "trash": r"trash|garbage"},
    {"soap": r"soap", "peroxide": r"(?:hydrogen\s+)?peroxide", "rubbing alcohol": r"rubbing\s+alcohol|alcohol(?=\s+(?:wipes?|pads?|swabs?))",
     "salt water": r"salt\s*water|salty\s+water|saline", "iodine": r"iodine|betadine", "bleach": r"bleach", "vinegar": r"vinegar"},
    {"plastic": r"plastic", "cloth": r"cloth", "paper": r"paper"},
    {"between": rf"between(?=\s+{_THE}\s+(?:knees|legs))|pillow\s+between", "behind": r"(?<=pillow )behind",
     "under": r"(?<=pillow )(?:under|beneath)", "on": r"(?<=pillow )(?:on|against|over)"},
    {"ketones": r"ketones?", "protein": r"(?<=for )protein|protein(?=\s+in\s+(?:your|the)\s+(?:urine|pee))"},
    # when
    {"asleep": r"(?:when|while|during)\s+(?:you(?:'re|\s+are)?\s+)?(?:sleep\w*|asleep)",
     "moving": r"(?:when|while|during|for|with)\s+(?:you(?:'re|\s+are)?\s+)?(?:walk\w*|exercis\w*|activity|active|exertion)",
     "sitting": rf"{_WHEN_YOU}(?:sit\w*|seated|resting)",
     "stairs": rf"{_WHEN_YOU}(?:climb\w*|(?:on|use|using)\s+(?:the\s+)?stairs)"},
    # where to go
    {"emergency room": r"emergency\s+(?:room|department|entrance)", "urgent care": r"urgent\s+care",
     "delivery room": r"labor\s+and\s+delivery|(?:maternity|birth\w*)\s+(?:unit|ward|center)", "pharmacy": r"pharmacy|drug\s?store",
     "outpatient": r"outpatient(?=\s+(?:entrance|door|desk|building|department|clinic))", "front desk": r"front\s+desk"},
    {name: rf"{name}(?=\s+(?:clinic|center|unit)\b)" for name in
     ("burn", "skin", "foot", "eye", "pain", "sleep", "memory", "travel", "hand", "spine", "breast", "vein", "stroke", "fracture", "hernia")},
    # who, and in which language
    {"nurse": r"nurses?|RN", "surgeon": r"surgeons?", "pharmacist": r"pharmacists?", "therapist": r"therapists?"},
    {"husband": r"husband", "wife": r"wife", "partner": r"partner", "yourself": r"yourself"},
    {"everyone": r"everyone|everybody|all\s+of\s+the\s+people|whole\s+family", "children": r"children|kids", "adults": r"adults"},
    {language: language for language in
     ("Spanish", "French", "Mandarin", "Cantonese", "Chinese", "Vietnamese", "Arabic", "Russian", "Korean", "Portuguese", "Hindi",
      "Urdu", "Somali", "Polish", "German", "Italian")},
    {"text": r"text(?:\s+messages?)?|SMS", "e-mail": r"e-?mails?", "letter": r"letter|(?<![-\w])mail", "portal": r"portal"},
    # vaccines
    {"Tdap": r"Tdap|tetanus", "MMR": r"MMR|measles", "flu": r"(?:flu|influenza)(?=\s+(?:shot|vaccin\w+))",
     "pneumonia": r"pneumo\w*(?=\s+(?:shot|vaccin\w+))", "shingles": r"shingles|Shingrix", "hepatitis B": r"hepatitis\s+B",
     "hepatitis A": r"hepatitis\s+A", "HPV": r"HPV|Gardasil", "COVID": r"COVID(?:-19)?", "RSV": r"RSV", "rotavirus": r"rotavirus",
     "polio": r"polio"},
)

# One by one, because "the same side" is the opposite of two things.
OPPOSITES = tuple(re.compile("|".join(rf"\b(?P<{side}>{words})\b" for side, words in zip("ab", pair)), re.I) for pair in _OPPOSITES)
KINDS = tuple(re.compile("|".join(rf"\b(?P<w{i}>{words})\b" for i, words in enumerate(kind.values())), re.I) for kind in _KINDS)
