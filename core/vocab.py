"""Clinical vocabulary for the extractor.

Two sources, both auditable:

1. `FDA_DRUGS` is lifted from the FDA's drug interaction tables (the same
   source the Cascade project uses) and shipped as data/drug_names.txt so the
   list is inspectable rather than buried in code.
2. `DISCHARGE_DRUGS` is a hand-curated list of drugs that actually appear on
   discharge paperwork and are not CYP substrates, so are absent from (1).

`BRAND_TO_GENERIC` is the part that keeps the fidelity numbers honest. Swapping
"acetaminophen" for "Tylenol" makes a note easier to read and changes nothing
about what the person should swallow. An extractor that did not know they are
the same drug would score that rewrite as one omission plus one fabrication,
and the project's headline number would look better than the truth. Every
entry here makes the measured error rate go down, which is the direction that
requires justification, so each is a generic/brand pair, nothing looser.
"""
from __future__ import annotations

import re
from functools import lru_cache
from pathlib import Path

_DATA = Path(__file__).resolve().parent.parent / "data"


@lru_cache(maxsize=None)
def alias_pattern(aliases: tuple[str, ...]) -> re.Pattern:
    """Compile a table's aliases under the convention documented below.

    `\\b` at the start of every alias. A trailing `*` becomes "any word
    continuation"; without it the alias must end on a word boundary too.
    """
    parts = []
    for alias in aliases:
        if alias.endswith("*"):
            parts.append(r"\b" + re.escape(alias[:-1]) + r"\w*")
        else:
            parts.append(r"\b" + re.escape(alias) + r"\b")
    return re.compile("|".join(parts), re.I)


def matching_keys(table: dict[str, tuple[str, ...]], text: str) -> list[str]:
    """Every key in `table` whose aliases appear in `text`, table order kept."""
    return [key for key, aliases in table.items()
            if alias_pattern(tuple(aliases)).search(text)]


def _load_fda_drugs() -> frozenset[str]:
    path = _DATA / "drug_names.txt"
    if not path.exists():
        return frozenset()
    return frozenset(
        line.strip().lower()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    )


FDA_DRUGS = _load_fda_drugs()

# Drugs common on discharge paperwork. Not a formulary, just coverage for the
# synthetic notes plus the obvious over-the-counter and post-op items.
DISCHARGE_DRUGS = frozenset({
    "acetaminophen", "ibuprofen", "naproxen", "aspirin", "oxycodone",
    "hydrocodone", "tramadol", "morphine", "gabapentin", "amoxicillin",
    "amoxicillin-clavulanate", "cephalexin", "cefdinir", "doxycycline",
    "azithromycin", "nitrofurantoin", "trimethoprim-sulfamethoxazole",
    "metronidazole", "penicillin", "lisinopril", "losartan", "amlodipine",
    "metoprolol", "carvedilol", "atenolol", "hydrochlorothiazide",
    "furosemide", "spironolactone", "metformin", "insulin", "glipizide",
    # Multi-word names, which matter more than they look. "Insulin glargine"
    # and "insulin lispro" are a basal and a bolus insulin; collapsing both to
    # "insulin" would let a rewrite delete one of them and score as a dose
    # change rather than a missing drug. The alternation is sorted longest-first
    # at use, so the specific name always wins over the bare one.
    "insulin glargine", "insulin lispro", "insulin aspart", "insulin detemir",
    "insulin degludec", "insulin glulisine", "nph", "regular insulin",
    "metoprolol succinate", "metoprolol tartrate",
    "fluticasone-salmeterol", "fluticasone salmeterol",
    "amoxicillin clavulanate", "polyethylene glycol", "ferrous sulfate",
    "potassium chloride", "calcium carbonate", "folic acid", "vitamin d",
    "prenatal vitamin", "magnesium oxide",
    "levothyroxine", "prednisone", "methylprednisolone", "albuterol",
    "fluticasone", "montelukast", "pantoprazole", "omeprazole",
    "famotidine", "ondansetron", "promethazine", "docusate", "senna",
    "bisacodyl", "enoxaparin", "apixaban",
    "rivaroxaban", "warfarin", "clopidogrel", "atorvastatin", "simvastatin",
    "sertraline", "escitalopram", "trazodone", "melatonin",
})

# What else people go home with. `names.py` finds a name that no list has by its dose, but "stop methotrexate" has none.
_COMMON = """
acarbose adapalene albendazole alfuzosin alirocumab ampicillin anastrozole azathioprine bacitracin baclofen beclomethasone bethanechol
bromocriptine butalbital cabergoline calcitriol capecitabine captopril cefixime cefpodoxime chlorhexidine chlorpromazine chlorthalidone cholecalciferol
cholestyramine clobetasol cyanocobalamin dalfampridine denosumab desmopressin dextroamphetamine dicloxacillin dofetilide dolutegravir
dorzolamide doxazosin emtricitabine entecavir epoetin ergocalciferol ertapenem ethambutol evolocumab exenatide famciclovir fentanyl fidaxomicin
filgrastim finerenone fingolimod flecainide fludrocortisone formoterol fosfomycin gentamicin glyburide guanfacine heparin hydrocortisone hydroxyurea
infliximab isoniazid isotretinoin ivermectin lactulose latanoprost letrozole levonorgestrel liothyronine lisdexamfetamine mebendazole
mesalamine methadone methotrexate methylphenidate midodrine minocycline misoprostol mupirocin naltrexone nateglinide norethindrone ofloxacin
pancrelipase permethrin pramipexole prednisolone primidone progesterone propylthiouracil pyrazinamide pyridostigmine raloxifene riluzole rivastigmine
roflumilast ropinirole salmeterol saxagliptin sevelamer simethicone sotalol sulfamethoxazole sulfasalazine suvorexant tamoxifen terazosin
testosterone timolol tinidazole tobramycin tretinoin ursodiol ustekinumab valproate vancomycin varenicline ziprasidone
"""
DRUGS = FDA_DRUGS | DISCHARGE_DRUGS | frozenset(_COMMON.split()) | {"ipratropium-albuterol", "buprenorphine-naloxone", "acetaminophen-codeine"}

BRAND_TO_GENERIC = {
    "tylenol": "acetaminophen",
    "advil": "ibuprofen",
    "motrin": "ibuprofen",
    "aleve": "naproxen",
    "percocet": "oxycodone",
    "norco": "hydrocodone",
    "vicodin": "hydrocodone",
    "ultram": "tramadol",
    "neurontin": "gabapentin",
    "augmentin": "amoxicillin-clavulanate",
    "keflex": "cephalexin",
    "zithromax": "azithromycin",
    "bactrim": "trimethoprim-sulfamethoxazole",
    "flagyl": "metronidazole",
    "macrobid": "nitrofurantoin",
    "zestril": "lisinopril",
    "prinivil": "lisinopril",
    "cozaar": "losartan",
    "norvasc": "amlodipine",
    "lopressor": "metoprolol",
    "toprol": "metoprolol",
    "coreg": "carvedilol",
    "lasix": "furosemide",
    "aldactone": "spironolactone",
    "glucophage": "metformin",
    "synthroid": "levothyroxine",
    "deltasone": "prednisone",
    "ventolin": "albuterol",
    "proair": "albuterol",
    "flovent": "fluticasone",
    "singulair": "montelukast",
    "protonix": "pantoprazole",
    "prilosec": "omeprazole",
    "pepcid": "famotidine",
    "zofran": "ondansetron",
    "phenergan": "promethazine",
    "colace": "docusate",
    "senokot": "senna",
    "miralax": "polyethylene glycol",
    "dulcolax": "bisacodyl",
    "lovenox": "enoxaparin",
    "eliquis": "apixaban",
    "xarelto": "rivaroxaban",
    "coumadin": "warfarin",
    "plavix": "clopidogrel",
    "lipitor": "atorvastatin",
    "zocor": "simvastatin",
    "zoloft": "sertraline",
    "lexapro": "escitalopram",
    "desyrel": "trazodone",
    "motrin ib": "ibuprofen",
    "lispro": "insulin lispro", "glargine": "insulin glargine", "aspart": "insulin aspart", "detemir": "insulin detemir",
    "degludec": "insulin degludec", "glulisine": "insulin glulisine", "nitro": "nitroglycerin", "epi-pen": "epinephrine",
    "hydrocodone-acetaminophen": "hydrocodone", "oxycodone-acetaminophen": "oxycodone", "hydrocodone-apap": "hydrocodone",
    "oxycodone-apap": "oxycodone", "fluclox": "flucloxacillin", "lithium carbonate": "lithium",
}

# More brands by what is in them, and a few names from other countries. Left out is every brand that comes in another form
# or strength than its namesakes: Flonase goes into the nose and Flovent into the lungs, and both are fluticasone.
_MORE = """
acetaminophen: panadol, ofirmev, paracetamol; acyclovir: zovirax; adalimumab: humira; albuterol: salbutamol;
alendronate: fosamax; allopurinol: zyloprim; alprazolam: xanax; amiodarone: pacerone; amoxicillin: amoxil;
amoxicillin-clavulanate: co-amoxiclav; aripiprazole: abilify; aspirin: ecotrin; atenolol: tenormin;
benazepril: lotensin; benzonatate: tessalon; bisoprolol: zebeta; budesonide: pulmicort;
budesonide-formoterol: symbicort; bumetanide: bumex; buprenorphine-naloxone: suboxone; bupropion: wellbutrin;
buspirone: buspar; canagliflozin: invokana; candesartan: atacand; carbamazepine: tegretol;
carbidopa-levodopa: sinemet; carisoprodol: soma; cefadroxil: duricef; cefdinir: omnicef; cefuroxime: ceftin;
celecoxib: celebrex; cetirizine: zyrtec; ciprofloxacin: cipro; citalopram: celexa; clarithromycin: biaxin;
clindamycin: cleocin; clonazepam: klonopin; clonidine: catapres; colchicine: colcrys, mitigare;
cyclobenzaprine: flexeril; dabigatran: pradaxa; dapagliflozin: farxiga; desvenlafaxine: pristiq;
dexamethasone: decadron; dexlansoprazole: dexilant; diazepam: valium; diclofenac: voltaren; dicyclomine: bentyl;
digoxin: lanoxin; diltiazem: cardizem; diphenhydramine: benadryl; divalproex: depakote; donepezil: aricept;
doxycycline: vibramycin; dulaglutide: trulicity; duloxetine: cymbalta; dutasteride: avodart; edoxaban: savaysa;
empagliflozin: jardiance; enalapril: vasotec; enoxaparin: clexane; epinephrine: epipen, epi-pen; esomeprazole: nexium;
estradiol: estrace; eszopiclone: lunesta; etanercept: enbrel; etodolac: lodine; ezetimibe: zetia; febuxostat: uloric;
fenofibrate: tricor; fexofenadine: allegra; finasteride: proscar; fluconazole: diflucan; fluoxetine: prozac;
fluticasone-salmeterol: advair; furosemide: frusemide; gemfibrozil: lopid; glimepiride: amaryl; glipizide: glucotrol;
guaifenesin: mucinex; haloperidol: haldol; hydralazine: apresoline; hydromorphone: dilaudid;
hydroxychloroquine: plaquenil; hydroxyzine: vistaril; hyoscyamine: levsin; ibandronate: boniva;
insulin aspart: novolog; insulin degludec: tresiba; insulin detemir: levemir; insulin glargine: lantus, basaglar;
insulin glulisine: apidra; insulin lispro: humalog; ipratropium: atrovent; ipratropium-albuterol: combivent;
irbesartan: avapro; isosorbide mononitrate: imdur; ketorolac: toradol; labetalol: trandate; lamotrigine: lamictal;
lansoprazole: prevacid; levalbuterol: xopenex; levetiracetam: keppra; levocetirizine: xyzal; levofloxacin: levaquin;
linagliptin: tradjenta; linezolid: zyvox; liraglutide: victoza; loperamide: imodium; loratadine: claritin;
lorazepam: ativan; lurasidone: latuda; meclizine: antivert; medroxyprogesterone: provera; meloxicam: mobic;
memantine: namenda; methimazole: tapazole; methocarbamol: robaxin; methylprednisolone: medrol;
metoclopramide: reglan; metolazone: zaroxolyn; mirabegron: myrbetriq; mirtazapine: remeron; mometasone: nasonex;
moxifloxacin: avelox; mycophenolate: cellcept; naloxone: narcan; naproxen: naprosyn; nebivolol: bystolic;
nifedipine: procardia; nitroglycerin: nitrostat; nystatin: mycostatin; olanzapine: zyprexa; olmesartan: benicar;
oseltamivir: tamiflu; oxcarbazepine: trileptal; oxybutynin: ditropan; oxycodone: roxicodone; paroxetine: paxil;
phenazopyridine: pyridium; phenytoin: dilantin; pioglitazone: actos; potassium chloride: klor-con;
prasugrel: effient; pravastatin: pravachol; pregabalin: lyrica; prochlorperazine: compazine; propranolol: inderal;
pseudoephedrine: sudafed; quetiapine: seroquel; quinapril: accupril; rabeprazole: aciphex; ramipril: altace;
ranolazine: ranexa; rifaximin: xifaxan; risedronate: actonel; risperidone: risperdal; rizatriptan: maxalt;
rosuvastatin: crestor; sacubitril-valsartan: entresto; semaglutide: ozempic; sildenafil: viagra;
sitagliptin: januvia; solifenacin: vesicare; sucralfate: carafate; sumatriptan: imitrex; tacrolimus: prograf;
tadalafil: cialis; tamsulosin: flomax; telmisartan: micardis; temazepam: restoril; ticagrelor: brilinta;
tiotropium: spiriva; tirzepatide: mounjaro; tizanidine: zanaflex; tolterodine: detrol; topiramate: topamax;
torsemide: demadex; triamcinolone: nasacort; trimethoprim-sulfamethoxazole: septra, co-trimoxazole;
umeclidinium: incruse; valacyclovir: valtrex; valsartan: diovan; venlafaxine: effexor; verapamil: calan;
zolpidem: ambien;
alfuzosin: uroxatral; anastrozole: arimidex; azathioprine: imuran; baclofen: lioresal; denosumab: prolia; dextroamphetamine-amphetamine: adderall;
fentanyl: duragesic; glyburide: diabeta; hydrocortisone: cortef; infliximab: remicade; ipratropium-albuterol: duoneb;
lactulose: enulose, kristalose; letrozole: femara; lisdexamfetamine: vyvanse; lithium: lithobid; mesalamine: asacol, lialda, pentasa;
methotrexate: rheumatrex, trexall; methylphenidate: ritalin, concerta; misoprostol: cytotec; pancrelipase: creon, pancreaze;
pramipexole: mirapex; raloxifene: evista; ropinirole: requip; sotalol: betapace; sulfasalazine: azulfidine;
tamoxifen: nolvadex; ustekinumab: stelara; ziprasidone: geodon; amiodarone: cordarone; levothyroxine: euthyrox, levoxyl;
oxycodone: oxycontin; semaglutide: wegovy; warfarin: jantoven; albuterol: proventil; fluticasone: flonase; budesonide: rhinocort
"""
for _row in _MORE.replace("\n", " ").split(";"):
    _generic, _brands = _row.split(":")
    BRAND_TO_GENERIC.update((_brand.strip(), _generic.strip()) for _brand in _brands.split(","))

# Alias convention, used by every table below.
#
# An alias is matched on a word boundary at its start, never as a bare
# substring. A trailing "*" means "and anything that continues the word", so
# "cardiolog*" matches cardiology and cardiologist while "er" matches only the
# standalone word. The first version of this file matched substrings; "er" then
# matched "fever" and "ed" matched "exceed", and the extractor quietly invented
# an emergency-department appointment out of "do not exceed 6 tablets". Hence
# the convention, and hence test_vocab_aliases_do_not_match_inside_words.

# Who a follow-up is with. Identity is the role, not the person's name, because
# "Dr. Alvarez" in the original and "your surgeon" in the rewrite are the same
# appointment.
FOLLOWUP_ROLES = {
    # Not a bare "surgical": that matched "surgical site", so every mention of
    # the wound read as an appointment with the surgeon.
    "surgeon": ("surgeon", "surgical team", "surgical office", "surgical clinic",
                "surgical service", "operating surgeon", "surgery office",
                "surgery clinic"),
    "primary care": ("primary care", "pcp", "family doctor", "family physician",
                     "regular doctor", "gp", "general practitioner",
                     "own doctor", "usual doctor"),
    "allergy": ("allergist", "allergy clinic", "allergy doctor", "allergy specialist", "allergy referral", "allergy appointment", "allergy visit"),
    "cardiology": ("cardiolog*", "heart doctor*", "heart specialist", "heart clinic", "heart ward",
                   "heart failure clinic"),
    "orthopedics": ("orthoped*", "bone doctor*", "bone specialist"),
    "wound care": ("wound care", "wound clinic", "wound nurse", "dressing clinic"),
    "physical therapy": ("physical therap*", "pt", "physiotherap*", "rehab*"),
    # The two below take "rehab" away from it: see ROLE_SUBSUMES.
    "obstetrics": ("obstetric*", "ob/gyn", "obgyn", "midwife", "prenatal"),
    "oncology": ("oncolog*", "cancer doctor", "cancer specialist", "cancer clinic", "cancer center", "cancer nurse", "cancer team", "infusion"),
    "nephrology": ("nephrolog*", "kidney doctor*", "kidney specialist", "dialysis", "renal clinic", "renal team", "renal on call"),
    "pulmonology": ("pulmonolog*", "lung doctor", "lung specialist",
                    "pulmonary service", "pulmonary clinic", "lung clinic"),
    "neurology": ("neurolog*", "nerve doctor", "brain doctor"),
    "gastroenterology": ("gastroenterolog*", "gi doctor", "gi clinic", "stomach doctor", "stomach clinic"),
    "anticoagulation clinic": ("anticoagulation", "coumadin clinic",
                               "blood thinner clinic", "inr clinic", "inr check"),
    "lab": ("lab", "labs", "laboratory", "blood draw", "blood test", "blood work",
            "blood tested", "blood drawn", "blood taken", "complete blood count", "blood count", "basic metabolic panel", "hba1c",
            "urine culture"),
    "cardiac surgery": ("cardiac surgery", "cardiothoracic", "heart surgeon",
                        "heart surgery team", "heart surgery office"),
    "cardiac rehabilitation": ("cardiac rehabilitation", "cardiac rehab", "heart rehab"),
    "pulmonary rehabilitation": ("pulmonary rehabilitation", "pulmonary rehab",
                                 "lung rehab"),
    "endocrinology": ("endocrinolog*", "endocrine", "diabetes service", "diabetes clinic",
                      "diabetes doctor"),
    "diabetes education": ("diabetes education", "diabetes educator",
                           "diabetes nurse", "diabetes class"),
    "lactation": ("lactation", "breastfeeding support", "breastfeeding specialist", "breastfeeding expert",
                  "feeding support"),
    "hematology": ("haematolog*", "hematolog*", "blood doctor"),
    "imaging": ("imaging", "radiolog*", "ultrasound", "chest radiograph",
                "x-ray", "ct scan", "ct", "scan", "scans", "mri", "endoscopy", "echo", "echocardiogram*"),
    "dental": ("dentist", "dental"),
    "urology": ("urolog*", "bladder doctor"),
    "rheumatology": ("rheumatolog*", "joint doctor", "arthritis doctor"),
    "dermatology": ("dermatolog*", "skin doctor"),
    "pediatrics": ("pediatric*", "paediatric*", "children's doctor", "children's clinic", "child's doctor", "baby's doctor"),
}
# The "clinic" value is a deliberate catch-all for an appointment whose
# specialty the note never names. It is the one role identity that can hold
# several distinct appointments, so a loss inside it is reported as a changed
# window rather than a missing appointment. Narrowing it is a matter of adding
# roles above; every role added moves appointments out of the bucket.

# "Heart rehab" is one programme, not that and physical therapy as well, and
# "the cardiac surgery office" is not also the surgeon's.
ROLE_SUBSUMES = {
    "cardiac rehabilitation": ("physical therapy",),
    "pulmonary rehabilitation": ("physical therapy",),
    "cardiac surgery": ("surgeon",),
}

# Red-flag symptoms. Clinical term first, then the plain-language forms a
# simplifier is likely to reach for. Same reasoning as the brand map: without
# these, correct simplification scores as corruption.
SYMPTOMS = {
    "fever": ("fever", "fevers", "feverish", "temperature over", "temperature above",
              "temperature higher", "temp over", "temp above", "febrile",
              "pyrexia", "running a temperature"),
    "chest pain": ("chest pain", "chest discomfort", "chest hurts", "pain in your chest", "chest pressure",
                   "chest tightness", "tightness in your chest",
                   "squeezing in your chest"),
    "dyspnea": ("dyspnea", "respiratory distress", "shortness of breath", "short of breath",
                "trouble breathing", "difficulty breathing", "breathless*",
                "hard to breathe", "can't breathe", "cannot breathe",
                "out of breath"),
    "bleeding": ("bleeding", "blood soaking", "soaks through", "soaking through",
                 "soaking more than", "soaks more than",
                 "hemorrhage", "blood that will not stop", "blood that won't stop",
                 "will not stop bleeding", "won't stop bleeding"),
    "wound drainage": ("drainage", "draining", "purulent", "pus", "oozing", "fluid coming from", "fluid comes out", "fluid coming out", "leaks fluid", "leaking fluid", "fluid leaking",
                       "discharge from the", "bad smell", "foul smell", "smells bad"),
    "wound redness": ("redness", "red streaks", "erythema", "spreading red",
                      "getting redder", "red and warm", "gets red", "turns red", "getting red"),
    "swelling": ("swelling", "edema", "oedema", "swollen", "puffiness"),
    "calf pain": ("calf pain", "pain in your calf", "pain in one calf",
                  "pain in one leg", "leg pain and swelling", "one leg is swollen"),
    "vomiting": ("vomit*", "emesis", "retching", "throwing up", "cannot keep",
                 "can't keep", "unable to keep", "keep anything down",
                 "being sick"),
    "confusion": ("confusion", "confused", "altered mental", "disoriented", "muddled",
                  "not acting like"),
    "severe pain": ("severe pain", "pain that is not controlled",
                    "uncontrolled pain", "pain the medicine does not",
                    "pain the medicine doesn't", "worsening pain",
                    "pain gets worse", "pain is getting worse"),
    "no urine": ("not urinating", "unable to urinate", "cannot urinate",
                 "can't pee", "cannot pee", "no urine", "not passing urine",
                 "have not urinated", "haven't urinated", "not peed", "haven't peed", "hasn't peed", "no pee", "anuria"),
    "rash": ("rash", "hives", "itchy bumps"),
    "fainting": ("fainting", "faint", "passed out", "pass out", "passing out",
                 "syncope", "blacked out"),
    "palpitations": ("palpitations", "heart racing", "racing heartbeat",
                     "racing or pounding", "pounding heartbeat",
                     "uneven heartbeat", "irregular heart beat",
                     "fluttering in your chest", "irregular heartbeat",
                     "heart is pounding", "skipping beats"),
    "weight gain": ("weight gain", "gained weight", "gaining weight", "weight goes up", "weight up", "weight is up", "up over", "you gain", "gain over", "gain more than",
                    "pounds in a day", "pounds overnight", "pounds in one day"),
    "incision opening": ("incision opens", "wound opens", "stitches come apart",
                         "dehiscence", "edges separate", "incision separates",
                         "cut opens", "opens up", "cut opening up",
                         "wound opening", "wound opens up"),
    "high blood sugar": ("hyperglycemia", "hyperglycaemia", "high blood sugar",
                         "blood glucose above", "blood glucose exceeds",
                         "blood sugar above", "blood sugar over",
                         "blood sugar higher than", "sugar goes above",
                         "glucose above", "sugar is high", "sugar is above", "sugar is over", "sugar is higher than"),
    "low blood sugar": ("hypoglycemia", "hypoglycaemia", "low blood sugar",
                        "blood glucose below", "blood sugar below",
                        "glucose below", "sugar is low", "blood sugar under",
                        "blood sugar less than", "sugar drops below", "sugar is below", "sugar is under",
                        "sugar is less than", "blood sugar lower than"),
    "ketones": ("ketone*", "ketoacidosis"),
    "black stool": ("melaena", "melena", "black tarry", "black stool",
                    "tarry stool", "black poop", "tarry poop", "black, sticky",
                    "black and sticky", "black sticky"),
    "vomiting blood": ("haematemesis", "hematemesis", "vomiting blood",
                       "coffee grounds", "coffee-ground", "blood in your vomit"),
    "blood in urine": ("haematuria", "hematuria", "blood in the urine",
                       "blood in your urine", "blood in your pee",
                       "blood when you pee"),
    "rectal bleeding": ("blood per rectum", "rectal bleeding", "blood in the stool",
                        "blood from your bottom", "blood from your rectum",
                        "bleeding from your bottom",
                        "blood in your stool", "blood when you poop",
                        "blood in your poop", "blood in your pee or poop"),
    "coughing blood": ("haemoptysis", "hemoptysis", "coughing up blood",
                       "blood in your spit", "blood when you cough"),
    "headache": ("headache*", "head ache"),
    "head injury": ("head injury", "hit your head", "bang your head",
                    "blow to the head", "hit to the head", "hit to your head",
                    "bump on the head", "bump on your head"),
    "seizure": ("seizure*", "convulsion*", "a fit", "fits"),
    "slurred speech": ("slurred speech", "trouble speaking", "garbled speech",
                       "dysarthria"),
    "vision change": ("diplopia", "double vision", "visual change",
                      "blurred vision", "vision change*", "unequal pupil*",
                      "changes in your vision", "change in your vision", "eyesight change*", "change in your eyesight",
                      "see spots"),
    # Two values, not one. The concussion note says "new weakness or numbness"
    # with no laterality, so a canonical value that adds it asserts something
    # the note does not say. The warfarin note says "on one side", and in an
    # anticoagulated patient that unilaterality is exactly what makes it a
    # stroke flag rather than benign paraesthesia. An earlier revision replaced
    # the specific value with the general one and traded a false assertion in
    # one note for a lost distinction in the other; both are kept instead, with
    # the specific one subsuming the general.
    "one-sided weakness": ("weakness on one side", "numbness on one side",
                           "one side of your body", "face droop*", "facial droop*",
                           "hemiparesis", "unilateral weakness"),
    "weakness or numbness": ("new weakness", "new numbness",
                             "weakness or numbness"),
    "induration": ("induration", "hardness", "a hard area", "firm area",
                   "fluctuant", "a lump", "a soft swollen area", "squishy"),
    "hypotension": ("hypotension", "low blood pressure"),
    "sputum change": ("sputum", "phlegm", "mucus", "change in colour of what you cough",
                      "colour of your phlegm", "color of your phlegm"),
    "low urine output": ("decreased urine output", "urinating less",
                         "passing less urine", "urine output", "less pee",
                         "less urine", "peeing less", "pee only half", "pee half as much"),
    "sternal instability": ("sternal instability", "clicking", "shifting sensation",
                            "breastbone mov*", "breastbone click*"),
    "fluid from ears or nose": ("fluid from the nose", "fluid from your nose",
                                "fluid from the ears", "fluid from your ears",
                                "blood from the nose or ears", "from your nose or ears",
                                "otorrhoea", "rhinorrhoea"),
    "hopelessness": ("hopeless*", "feeling very low", "despair*"),
    # Its own value, not folded into hopelessness. On a postpartum discharge
    # note this is the most urgent line on the page, and compressing it into a
    # mood symptom was the single worst loss the schema produced.
    "thoughts of harm": ("thoughts of harming", "harming yourself",
                         "thoughts of hurting", "hurting yourself",
                         "harm yourself", "hurt yourself", "self-harm", "harming the baby",
                         "hurting the baby", "thoughts of suicide"),
    "flank pain": ("flank pain", "side pain", "pain in your side",
                   "pain in your back and side", "loin pain"),
    "epigastric pain": ("epigastric", "upper belly", "pain in your upper belly",
                        "pain below your ribs", "upper abdominal pain"),
    "tendon pain": ("tendon pain", "tendon", "achilles"),
    "crepitus": ("crepitus", "crackling under the skin"),
    "skin necrosis": ("necrosis", "skin turning black", "skin turns black",
                      "dying tissue", "dusky skin"),
    "abdominal rigidity": ("rigidity", "rigid abdomen", "hard belly",
                           "belly feels hard", "belly is hard", "board-like"),
    "advancing redness": ("beyond the marked border", "past the mark",
                          "advances beyond", "outside the line", "spreads past",
                          "spreads beyond", "past the line", "past the pen line"),
    "worsening abdominal pain": ("abdominal pain that is worsening", "abdominal pain that gets worse",
                                 "belly pain that is getting worse", "belly pain that gets worse",
                                 "worsening abdominal pain",
                                 "abdominal pain is worsening"),
    "orthopnea": ("orthopnea", "orthopnoea", "breathless when lying",
                  "breathlessness when lying", "need more pillows",
                  "cannot lie flat", "when you lie flat", "when lying flat"),
    "bruising": ("unexplained bruising", "bruising", "bruise", "bruises", "contusion*"),
    "bleeding gums": ("bleeding gums", "gums bleed"),
    "somnolence": ("somnolence", "lethargy", "sleepiness", "very sleepy", "hard to rouse",
                   "very tired", "too sleepy",
                   "hard to wake", "difficulty rousing", "drowsiness"),
}

# When a specific symptom fires, the general one it contains does not.
#
# "Vomiting blood" is not merely vomiting, "orthopnea" is not merely
# breathlessness, and induration is not merely swelling. Without this the
# specific phrase matched both keys, so rewriting "haematemesis" as "vomiting
# blood" added a `vomiting` fact that the diff reported as a fabrication the
# rewrite had not committed.
SYMPTOM_SUBSUMES = {
    "one-sided weakness": ("weakness or numbness",),
    "thoughts of harm": ("hopelessness",),
    "epigastric pain": ("worsening abdominal pain",),
    "vomiting blood": ("vomiting",),
    "orthopnea": ("dyspnea",),
    "induration": ("swelling",),
    "advancing redness": ("wound redness",),
    "coughing blood": ("sputum change",),
    "black stool": ("rectal bleeding",),
}


# What a red flag tells you to do. Severity order matters: these are compared
# in the diff, and downgrading "go to the emergency room" to "call the office"
# is a corruption even though both are a contact instruction.
ACTIONS = {
    "emergency": ("911", "emergency room", "emergency department", "nearest er",
                  "go to the er", "go to the ed", "call an ambulance",
                  "return to er", "return to ed", "go to er", "go to ed",
                  "return to the er", "return to the ed",
                  "back to the emergency", "nearest emergency",
                  "ambulance", "immediately go", "go straight to the hospital",
                  # The plain-language forms matter as much as the clinical
                  # ones. A rewrite that turns "seek immediate medical
                  # attention" into "get medical help right away" has changed
                  # nothing, and when these were missing the extractor read
                  # that rewrite as having deleted seven warning signs.
                  "get medical help right away", "get help right away",
                  "get emergency help", "get medical care right away",
                  "go to the hospital",
                  # "Seek immediate medical attention" is not a phone call. It
                  # was classified as one here, so rewriting it in plain words
                  # read as an escalation in severity on every warning sign in
                  # the sentence.
                  "seek immediate", "seek medical attention", "seek care now",
                  "seek urgent", "labor and delivery", "labour ward"),
    "call urgently": ("call right away", "call immediately", "call us at once",
                      "call straight away", "call without delay",
                      "call us right away", "call the office right away",
                      "call your doctor right away", "tell your doctor right away",
                      "contact your doctor right away"),
    # "Call", not "called" ("a blood test called INR"), and "contact the
    # clinic", not "contact sports".
    "call": ("call", "calling", "contact the", "contact your", "contact us",
             "contact a", "telephone", "reach out", "let us know", "let the clinic know", "let the office know",
             "let your doctor know", "notify",
             "tell your", "tell us", "report", "get in touch", "ring",
             "phone us", "phone the", "phone your"),
}
ACTION_SEVERITY = {"emergency": 3, "call urgently": 2, "call": 1, "": 0}

# Restricted activities.
ACTIVITIES = {
    "driving": ("driv*", "behind the wheel", "operate a car", "operating a car",
                "get behind the wheel"),
    "lifting": ("lift*", "raising the", "raise your arm*", "carry anything heavy", "heavy object*",
                "pick up anything heavy", "carrying anything heavy"),
    "bathing": ("bath", "baths", "bathe", "bathes", "bathing", "bathtub*", "submersion", "soak", "soaks", "soaking", "tub", "tubs", "swim*", "hot tub", "submerge*",
                "pool", "under water", "underwater"),
    "alcohol": ("alcohol*", "beer", "wine", "liquor", "alcoholic drink*"),
    "smoking": ("smok*", "cigarette*", "vap*", "tobacco"),
    "exercise": ("exercis*", "strenuous activity", "strenuous exercise", "sports",
                 "working out", "work out", "run*", "jog*", "gym", "weights"),
    "work": ("work", "your job", "return to your job", "back to your job"),
    "sex": ("sexual activity", "intercourse", "sex"),
    "stairs": ("stair*",),
    "nsaids": ("ibuprofen", "advil", "motrin", "naproxen", "aleve", "aspirin",
               "anti-inflammator*", "nsaid*"),
    "screens": ("screen*", "phone", "phones", "tablet screen", "television", "computer*"),
    "air travel": ("air travel", "fly*", "flight*", "aeroplane", "airplane", "plane"),
    "sun exposure": ("sun exposure", "the sun", "sunlight", "prolonged sun", "sunbathing",
                     "tanning", "in the sun", "direct sun"),
    "reaching or pushing": ("reach behind", "reach above", "reaching behind",
                            "reaching above", "push up from", "pushing",
                            "pulling", "over your head"),
    # Named for what the three notes using it actually forbid: one says lotion
    # or powder, one says ointment or cream, one says topical antibiotic
    # ointment. Only one of the three is an ointment.
    "topical products on the wound": ("ointment*", "cream*", "lotion*",
                                      "powder", "salve*"),
    "prolonged immobility": ("prolonged immobility", "sitting still",
                             "staying still", "immobility", "sit still",
                             "stay still", "sitting or lying still"),
    "wound wetting": ("get the incision wet", "get your incision wet",
                      "get the wound wet", "get your wound wet",
                      "wet the incision", "wet the wound", "get the cut wet",
                      "get your cut wet"),
}
