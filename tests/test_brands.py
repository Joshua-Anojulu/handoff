"""The brand names a second time, so that a slip in `core/vocab.py` can't hide: "Xarelto" read as apixaban would let one
blood thinner pass for another.

The first list says what an open dictionary has for each brand (drug-named-entity-recognition 2.0.9 on PyPI, MIT licence,
made from DrugBank's open data, MedlinePlus and MeSH). The second one is what that dictionary doesn't have, written by hand.
"""
from __future__ import annotations

import re

import pytest

from core.extract import canonical_drug
from core.vocab import BRAND_TO_GENERIC

IN_THE_DICTIONARY = """
abilify = aripiprazole; accupril = quinapril; aciphex = rabeprazole; actonel = risedronate; actos = pioglitazone;
advil = ibuprofen; aldactone = spironolactone; aleve = naproxen; allegra = fexofenadine; altace = ramipril;
amaryl = glimepiride; ambien = zolpidem; amoxil = amoxicillin; antivert = meclizine; apresoline = hydralazine;
aricept = donepezil; arimidex = anastrozole; asacol = mesalamine; aspart = insulin aspart; atacand = candesartan;
ativan = lorazepam; atrovent = ipratropium; avapro = irbesartan; avelox = moxifloxacin; avodart = dutasteride;
azulfidine = sulfasalazine; benadryl = diphenhydramine; benicar = olmesartan; bentyl = dicyclomine; betapace = sotalol;
biaxin = clarithromycin; boniva = ibandronate; brilinta = ticagrelor; bumex = bumetanide; buspar = buspirone;
bystolic = nebivolol; calan = verapamil; carafate = sucralfate; cardizem = diltiazem; catapres = clonidine;
ceftin = cefuroxime; celebrex = celecoxib; celexa = citalopram; cellcept = mycophenolate; cialis = tadalafil;
cipro = ciprofloxacin; claritin = loratadine; cleocin = clindamycin; clexane = enoxaparin; colcrys = colchicine;
compazine = prochlorperazine; concerta = methylphenidate; cordarone = amiodarone; coreg = carvedilol;
cortef = hydrocortisone; coumadin = warfarin; cozaar = losartan; creon = pancrelipase; crestor = rosuvastatin;
cymbalta = duloxetine; cytotec = misoprostol; decadron = dexamethasone; deltasone = prednisone; demadex = torsemide;
desyrel = trazodone; detemir = insulin detemir; detrol = tolterodine; dexilant = dexlansoprazole; diabeta = glyburide;
diflucan = fluconazole; dilaudid = hydromorphone; diovan = valsartan; ditropan = oxybutynin; dulcolax = bisacodyl;
duragesic = fentanyl patch; duricef = cefadroxil; ecotrin = aspirin; effexor = venlafaxine; effient = prasugrel;
eliquis = apixaban; enbrel = etanercept; epipen = epinephrine; evista = raloxifene; farxiga = dapagliflozin;
femara = letrozole; flagyl = metronidazole; flexeril = cyclobenzaprine; flomax = tamsulosin; flonase = fluticasone;
flovent = fluticasone; fosamax = alendronate; frusemide = furosemide; geodon = ziprasidone;
glargine = insulin glargine; glucophage = metformin; glucotrol = glipizide; haldol = haloperidol;
humalog = insulin lispro; humira = adalimumab; imitrex = sumatriptan; imodium = loperamide; imuran = azathioprine;
inderal = propranolol (cardiovascular); invokana = canagliflozin; januvia = sitagliptin; jardiance = empagliflozin;
keppra = levetiracetam; klonopin = clonazepam; lamictal = lamotrigine; lanoxin = digoxin; lantus = insulin glargine;
lasix = furosemide; latuda = lurasidone; levaquin = levofloxacin; levoxyl = levothyroxine; lexapro = escitalopram;
lialda = mesalamine; lioresal = baclofen; lipitor = atorvastatin; lispro = insulin lispro;
lithium carbonate = lithium carbonate; lithobid = lithium; lodine = etodolac; lopid = gemfibrozil;
lopressor = metoprolol; lotensin = benazepril; lovenox = enoxaparin; lunesta = eszopiclone; lyrica = pregabalin;
macrobid = nitrofurantoin; maxalt = rizatriptan; medrol = methylprednisolone; micardis = telmisartan;
mirapex = pramipexole; mobic = meloxicam; motrin = ibuprofen; mounjaro = tirzepatide; mucinex = guaifenesin;
mycostatin = nystatin; myrbetriq = mirabegron; namenda = memantine; naprosyn = naproxen; narcan = naloxone;
nasacort = triamcinolone; nasonex = mometasone; neurontin = gabapentin; nexium = esomeprazole;
nitrostat = nitroglycerin sublingual; nolvadex = tamoxifen; norvasc = amlodipine; ofirmev = acetaminophen;
omnicef = cefdinir; oxycontin = oxycodone; ozempic = semaglutide; pacerone = amiodarone; panadol = acetaminophen;
paracetamol = acetaminophen; paxil = paroxetine; pentasa = mesalamine; pepcid = famotidine; phenergan = promethazine;
plaquenil = hydroxychloroquine; plavix = clopidogrel; pradaxa = dabigatran; pravachol = pravastatin;
prevacid = lansoprazole; prilosec = omeprazole; prinivil = lisinopril; pristiq = desvenlafaxine; proair = albuterol;
procardia = nifedipine; prograf = tacrolimus; prolia = denosumab; proscar = finasteride; protonix = pantoprazole;
proventil = albuterol; provera = medroxyprogesterone; prozac = fluoxetine; pulmicort = budesonide;
pyridium = phenazopyridine; ranexa = ranolazine; reglan = metoclopramide; remeron = mirtazapine; remicade = infliximab;
requip = ropinirole; restoril = temazepam; rheumatrex = methotrexate; rhinocort = budesonide; risperdal = risperidone;
ritalin = methylphenidate; robaxin = methocarbamol; salbutamol = albuterol; savaysa = edoxaban; senokot = senna;
seroquel = quetiapine; singulair = montelukast; spiriva = tiotropium; stelara = ustekinumab; sudafed = pseudoephedrine;
tamiflu = oseltamivir; tapazole = methimazole; tegretol = carbamazepine; tenormin = atenolol; tessalon = benzonatate;
topamax = topiramate; toprol = metoprolol; toradol = ketorolac; tradjenta = linagliptin; trandate = labetalol;
tricor = fenofibrate; trileptal = oxcarbazepine; trulicity = dulaglutide; tylenol = acetaminophen; uloric = febuxostat;
ultram = tramadol; uroxatral = alfuzosin; valium = diazepam; valtrex = valacyclovir; vasotec = enalapril;
ventolin = albuterol; vesicare = solifenacin; viagra = sildenafil; vibramycin = doxycycline; victoza = liraglutide;
vistaril = hydroxyzine; voltaren = diclofenac; vyvanse = lisdexamfetamine; wegovy = semaglutide;
wellbutrin = bupropion; xanax = alprazolam; xarelto = rivaroxaban; xifaxan = rifaximin; xopenex = levalbuterol;
xyzal = levocetirizine; zanaflex = tizanidine; zaroxolyn = metolazone; zebeta = bisoprolol; zestril = lisinopril;
zetia = ezetimibe; zithromax = azithromycin; zocor = simvastatin; zofran = ondansetron; zoloft = sertraline;
zovirax = acyclovir; zyloprim = allopurinol; zyprexa = olanzapine; zyrtec = cetirizine; zyvox = linezolid;
adderall = amphetamine; advair = fluticasone and salmeterol; apidra = insulin glulisine (rdna origin);
bactrim = trimethoprim/sulfamethoxazole; basaglar = insulin glargine (rdna origin); co-amoxiclav = co-amoxiclav;
co-trimoxazole = co-trimoxazole; colace = stool softeners; combivent = albuterol and ipratropium;
depakote = valproic acid; duoneb = albuterol and ipratropium; entresto = valsartan and sacubitril;
estrace = estrogen vaginal; euthyrox = thyroxine; klor-con = potassium; levemir = insulin detemir (rdna origin);
miralax = polyethylene glycol 3350; novolog = insulin aspart (rdna origin); pancreaze = pancreatic enzymes;
septra = trimethoprim/sulfamethoxazole; suboxone = buprenorphine/naloxone; symbicort = budesonide/formoterol;
synthroid = thyroxine; tresiba = insulin degludec (rdna origin)
"""
BY_HAND = """
augmentin = amoxicillin-clavulanate; degludec = insulin degludec; dilantin = phenytoin; enulose = lactulose;
epi-pen = epinephrine; fluclox = flucloxacillin; glulisine = insulin glulisine;
hydrocodone-acetaminophen = hydrocodone; hydrocodone-apap = hydrocodone; imdur = isosorbide mononitrate;
incruse = umeclidinium; jantoven = warfarin; keflex = cephalexin; kristalose = lactulose; levsin = hyoscyamine;
mitigare = colchicine; motrin ib = ibuprofen; nitro = nitroglycerin; norco = hydrocodone;
oxycodone-acetaminophen = oxycodone; oxycodone-apap = oxycodone; percocet = oxycodone; roxicodone = oxycodone;
sinemet = carbidopa-levodopa; soma = carisoprodol; trexall = methotrexate; vicodin = hydrocodone
"""
# The same thing by another name, as the dictionary has it
SAME = {
    "trimethoprim/sulfamethoxazole": "trimethoprim-sulfamethoxazole", "co-trimoxazole": "trimethoprim-sulfamethoxazole",
    "co-amoxiclav": "amoxicillin-clavulanate", "buprenorphine/naloxone": "buprenorphine-naloxone",
    "budesonide/formoterol": "budesonide-formoterol", "fluticasone and salmeterol": "fluticasone-salmeterol",
    "albuterol and ipratropium": "ipratropium-albuterol", "valsartan and sacubitril": "sacubitril-valsartan",
    "stool softeners": "docusate", "valproic acid": "divalproex", "estrogen vaginal": "estradiol",
    "potassium": "potassium chloride", "polyethylene glycol 3350": "polyethylene glycol", "thyroxine": "levothyroxine",
    "nitroglycerin sublingual": "nitroglycerin", "amphetamine": "dextroamphetamine-amphetamine", "fentanyl patch": "fentanyl",
    "lithium carbonate": "lithium", "pancreatic enzymes": "pancrelipase",
}


def pairs(block: str) -> dict[str, str]:
    return dict(pair.strip().split(" = ") for pair in block.replace("\n", " ").split(";") if pair.strip())


WRITTEN_TWICE = {**pairs(IN_THE_DICTIONARY), **pairs(BY_HAND)}


def test_no_brand_is_written_only_once():
    assert set(WRITTEN_TWICE) == set(BRAND_TO_GENERIC)


@pytest.mark.parametrize("brand", sorted(WRITTEN_TWICE))
def test_what_is_in_it(brand):
    there = re.sub(r" \((?:rdna origin|cardiovascular)\)$", "", WRITTEN_TWICE[brand])
    assert canonical_drug(brand) == SAME.get(there, there)
