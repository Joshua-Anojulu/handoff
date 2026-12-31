# Handoff

Hospitals send people home with a sheet of instructions written for other
medical staff. Putting it into plain English is the easy half. The hard half is
checking that the plain version still says the same thing, because *"take 5 mg
twice daily for 10 days"* can turn into *"take your pill twice a day"* and read
better while meaning less.

Handoff rewrites a discharge note, then re-reads its own rewrite and lists
every instruction the rewrite dropped, changed or invented.

![Three columns in a browser. On the left, the original note: insulin glargine
18 units at bedtime. In the middle, the checker reports one corruption, "the
dose for insulin glargine changed from 18 to 9", fidelity 0.933, and a table
showing dose 18 against dose 9. On the right, the rewrite, which says 9
units.](docs/verifier.png)

The middle column is the whole project. The rewrite in this shot halved an
insulin dose, and the checker found it by re-reading the rewrite, not by being
told where to look. The halving was planted on purpose, because that is how I
can know the right answer: see section 2. Rebuild this page with
`python scripts/build_web_data.py --simplifier lossy --max-rounds 1`, serve
`web/` and pick the dka note. That command overwrites `web/data.json`, and
`python scripts/build_web_data.py` puts the committed version back.

**One number.** I broke a single instruction in a note on purpose, 204 times
across twelve kinds of error, and the checker found all 204 and reported
nothing I had not broken. Read it with its limit: I built the checker and the
error generator alongside each other, so this says the checker handles twelve
known kinds of mistake, not that it would handle a thirteenth.

**What is measured and what is not.** Every number on this page comes from
`python eval.py` run on my machine, offline, with no API key. In those runs the
rewriting is done by a substitution table, not by a language model. The path
that calls Claude is written and covered by tests, but **it has never been run
against the API**, so I have no measurement of how a model does on this task.
Section 3 is the place that gap matters most, and it says so again there.

**A prototype, not medical advice.** Nothing here has been clinically
validated or reviewed by a clinician. Do not run it on a real discharge note
and do not use anything it produces to decide anything about anyone's care.
All fifteen notes are invented for this project, so no real patient data is
involved at any point.

## Try it

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python eval.py                     # every number below, offline, about 3 seconds
python -m http.server -d web 8000  # then open http://localhost:8000/
```

The page loads `web/data.json` with `fetch`, which browsers block on `file://`,
so it has to be served. Opening `web/index.html` straight off disk shows an
empty page.

---

## The design decision everything else rests on

**The extractor is deterministic.** Regular expressions and a clinical
vocabulary, not a language model.

This is the reason the numbers mean anything. If the extractor were a model, a
model would be grading a model: the measurement would inherit the grader's
blind spots, two runs would disagree, and nobody could reproduce the score.
Regex is worse at language and far better at being an instrument. The model's
job here is the rewrite, which is the part that needs language.

The second half of that decision: **one code path**. Nothing in
`core/extract.py` knows whether the text it is reading is an original or a
simplification. The moment such a flag exists the comparison stops meaning
anything.

The cost is that the extractor's own accuracy has to be measured rather than
assumed. That is what the gold labels are for, and it is the first number
below.

## Results

### 1. Is the instrument any good?

The extractor against hand-labelled gold facts for all fifteen notes. The
labelling was done by a second model, given the notes and a fixed value space
and not shown the extractor, so this is agreement with an independent reading
rather than with itself. Both rounds of labels are in `data/gold/`.

| | identity F1 | exact value agreement |
|---|---|---|
| current extractor vs round-1 labels | 0.879 | 0.780 |
| current extractor vs round-2 labels | 0.907 | 0.910 |

Round-2 labels were written after the round-1 findings changed the schema, so
the higher row is partly agreement with changes those findings caused. The
honest reading is the lower one.

I also have a note of a first measurement, 0.884 and 0.694, taken before any
of this was fixed. I cannot reproduce it from this repository, because the
code it measured is gone, so treat it as a memory rather than a result.

Medications score highest (F1 0.992, the family where an error matters most).
Restrictions score lowest (0.761 then 0.800), and section 5 says why.
`python eval.py --study extraction` prints the per-family table and every
single disagreement.

**What the labelling found.** Three findings were design flaws rather than
scoring disagreements, and all three are fixed:

- **A phased regimen had nowhere to go.** *"Apixaban 10 mg twice daily for 7
  days, then 5 mg twice daily for at least 6 months"* produced a fact that said
  to **stop a blood thinner on day 7 after a pulmonary embolism**. Five notes
  prescribe in phases. In two the second phase is a different dose, in three it
  is *"then stop"* or *"then as needed"*, and in all five the dropped half was
  the plan. The schema now carries a second phase.
- **A threshold was a bare number, so its direction was lost.** *"Below 70
  mg/dL"* and *"above 300 mg/dL"* both stored as a number were
  indistinguishable, which turns a low-blood-sugar rule into a high-blood-sugar
  one. Thresholds now carry direction, unit and, where there is one, the
  denominator: *"over 3 pounds per day"* rather than *"3"*.
- **A restriction's conditional clause was dropped.** *"Do not drive for 5
  days, and not at all while taking oxycodone"* appears in four notes, and
  every one produced a fact clearing the patient to drive on day 6 while still
  taking an opioid.

It also caught a regression I introduced while fixing its own complaint. I
replaced the symptom `one-sided weakness` with `weakness or numbness` when I
should have added it, and the warfarin note's *"new weakness or numbness on one
side"* lost the laterality that makes it a stroke flag. Both values exist now,
and the two readings still disagree about which one that line is: the extractor
keeps the laterality, the round-2 labels do not. That is one spurious and one
missed red flag in the round-2 table, and I left it rather than editing the
label to agree with my code.

### 2. Does the detector detect?

Measuring the verifier against a simplifier's output is circular, because
nobody knows the right answer for a given rewrite. Measuring it against a
deliberate edit is not, because the right answer is whatever was edited.

Twelve families of injected error, each declaring in advance what it broke:

| mutation | cases | found | rate |
|---|---|---|---|
| drop a medication | 29 | 29 | 1.000 |
| halve a dose | 30 | 30 | 1.000 |
| drop "as needed" | 18 | 18 | 1.000 |
| drop a course length | 12 | 12 | 1.000 |
| drop a daily ceiling | 9 | 9 | 1.000 |
| downgrade an emergency instruction to a phone call | 8 | 8 | 1.000 |
| replace a threshold with a plain phrase | 11 | 11 | 1.000 |
| drop a follow-up | 28 | 28 | 1.000 |
| triple an appointment window | 28 | 28 | 1.000 |
| drop a restriction's duration | 13 | 13 | 1.000 |
| drop a weight limit | 3 | 3 | 1.000 |
| invent a medication | 15 | 15 | 1.000 |
| **all** | **204** | **204** | **1.000** |

**Zero false reports.** Across the 204 mutated notes the detector never
reported anything the mutation had not declared. That column matters as much as
the first, because a detector that flags everything scores 1.000 on detection
alone.

The limit, again: the detector and the harness grew together. Four early false
reports were resolved by fixing the extractor and two by fixing the harness.

### 3. Does the loop do anything?

If the diff is not empty, the discrepancies go back to the simplifier as
constraints and it tries again, three rounds at most. A note it still cannot
simplify without losing something is surfaced for review rather than shipped.

To test that, I wrap the offline simplifier so it injects one error of known
identity into each first draft (`--simplifier lossy`). The one-shot column is
literally round 1 of the same run, so this is the same simplifier and the same
note, not a second sample.

| | one-shot | looped |
|---|---|---|
| pooled fidelity | 0.944 | **1.000** |
| weighted fidelity | 0.889 | **1.000** |
| notes with no errors | 0 / 15 | **15 / 15** |
| corruptions | 15 | **0** |

All fifteen were repaired on the second round. The reading level pays for it in
places (the knee-replacement note goes from grade 7.3 to 8.4) because the
offline simplifier repairs by restating the original line word for word. That
is a blunt fix, and the table shows which way the trade went rather than hiding
it.

With the plain offline simplifier there is **no difference at all**, because it
loses nothing on the first pass. That is a fact about the simplifier, not about
the loop, and the evaluation prints that sentence on screen rather than quietly
reporting a flattering number.

What none of this shows is the loop around a real model, which is the case the
project is for. That run needs an API key and has not happened.

### 4. Reading level, measured two ways

Flesch-Kincaid counts syllables. By that measure "anticoagulant" (5 syllables)
is easier than "responsibility" (6). General-English word frequency says
otherwise.

```
clinical term       zipf   plain term          zipf
anticoagulant       2.42   responsibility      4.75
dyspnea             2.16   breathless          3.19
ambulate            1.40   walk                5.08
dehiscence          1.79   opening             4.94
prophylaxis         2.59   prevention          4.28
```

At a Zipf threshold of 3.0, 19 of 20 clinical terms fall below it and 17 of 20
plain terms sit at or above it. Four words land on the wrong side and all four
are worth stating: "incision" (3.16) is common enough to pass as plain,
"redness" (2.95) and "painkiller" (2.77) are flagged though they are plain, and
"flare-up" written as one word (1.28) is rarer than "exacerbation".
`python eval.py --study threshold` prints the table the threshold rests on, so
it can be argued with rather than taken on faith.

So Handoff reports **two** numbers, because a rewrite can move the first and
not the second: shorten the sentences, keep the jargon, and Flesch-Kincaid will
congratulate you.

Across the corpus, offline simplifier:

| | before | after |
|---|---|---|
| mean reading grade | 8.57 | 7.25 |
| unexplained rare terms | 183 | 88 |
| fidelity | | 1.000 |

Drug names are counted apart from avoidable jargon. "Warfarin" is a rare word,
and the alternative to naming the drug is not naming the drug. Counting it as
jargon would make the metric reward unsafe rewrites.

### 5. What the schema cannot hold

**Fifty instructions in these fifteen notes fit none of the four families**
(58 before the schema revision moved eight of them in). Weigh yourself each
morning. Use the incentive spirometer ten times an hour. Restrict sodium to 2
grams daily. Elevate the leg above your heart. Check urine ketones if glucose
exceeds 250.

They are excluded from every fidelity score here, which means **a rewrite could
lose all fifty and still score 1.000.** That is the most important limitation
of the measurement, and the reason this section exists rather than being left
for a reader to find. Against the 274 facts the schema does hold, it is about
fifteen per cent of the instructions in a note going unmeasured.
`python eval.py --study extraction` prints every one of them.

They are not a vocabulary gap that more enum values would close. They need a
fifth family, something like `self_care` with an action, a quantity and a
frequency. That is the next structural change.

Other known gaps, in the order they matter:

- No action value for *"stop the drug"*, so *"report any tendon pain
  immediately and discontinue the drug"* is half-represented.
- Restrictions have no second phase, so concussion's *"no screens for 24 hours,
  then limit screen exposure"* keeps only the ban. Same failure as the apixaban
  one, one family over.
- The second-phase fields hardcode exactly two phases. Enough for these notes.
  An ordinary three-step steroid taper would break it.
- `condition` is free text with no rule for canonical form, which is the
  largest remaining source of avoidable disagreement between the two readings.
- Home oxygen (*"2 litres per minute by nasal cannula"*) cannot be
  represented: no flow-rate unit, no continuous frequency, no cannula route.
- `reaching or pushing` merges two distinct sternal precautions, and the CABG
  sentence *"no lifting, pushing, or pulling anything over 10 pounds"*
  straddles it and `lifting` with no rule for which wins.

### 6. The bug class that cost the most

The subtlest failure here is not in the model and not in the diff.

If the simplifier rewrites a phrase the extractor recognises into a phrase it
does not, the fidelity score reports an information loss **that did not
happen**. Three real instances, each found by hand and each costing a debugging
session:

| rewrite | what broke |
|---|---|
| "seek immediate medical attention" to "get medical help right away" | the plain form was in no action table, so seven warning signs vanished at once |
| "follow up with cardiology" to "see cardiology" | the cue required "see your", so an appointment vanished |
| "emesis" to "vomiting" | "emesis" was in no symptom table, so the rewrite looked like it had invented a warning sign |

`scripts/check_vocab.py` now asserts the invariant mechanically. For every
substitution the glossary can make, if the source phrase resolves to a
canonical value or trips one of the extractor's gating patterns, the
replacement must resolve to the same value and trip the same gate. It checks
230 substitutions, and the test suite runs it, so a glossary change that
breaks the invariant fails.

---

## Running everything

```bash
python eval.py                        all studies, offline, no key needed
python eval.py --study sensitivity    just the injected-error study
python eval.py --study headline --simplifier lossy    the loop repairing
python eval.py --json results.json    machine-readable

python -m pytest tests/ -q            182 tests, about 6 seconds
python scripts/check_vocab.py         the vocabulary invariant on its own
python scripts/build_web_data.py      regenerate web/data.json
```

`.github/workflows/check.yml` runs the tests, the evaluation and a check that
`web/data.json` still matches the code, on every push and pull request. It
needs no key and no network beyond installing the three dependencies.

**The model-backed path.** The offline simplifier is a substitution table. It
cannot restructure a sentence, so it loses almost nothing and only reaches
grade 7.25. **Its 1.000 fidelity is the floor, not a result.** It is the
control, and the number worth having is the one this would produce:

```bash
export ANTHROPIC_API_KEY=...
python eval.py --study headline --simplifier claude --json claude-results.json
```

That runs Claude Sonnet 5.5 (`claude-sonnet-5-5`) at its default effort.
`--model` and `--effort` change either, and the exact model is printed in the
study header and recorded in the JSON, so a number can always say which model
produced it. Fifteen notes at up to three rounds each is at most 45 requests.
**I have not run it.** Everything here is a decision about how it should run,
not a report of how it did.

One of those decisions matters more than it looks. Current models think before
they answer and the thinking counts against `max_tokens`, so a tight cap can
spend the whole budget and return no text. An empty or truncated response is
raised as an error instead of being scored, because the loop would otherwise
grade half a rewrite as one that dropped the second half of the note, and
report that as the model's fidelity. That, and sending no sampling parameters,
are covered by tests against a fake response object, which is as far as
testing goes without a key.

The key is read from the environment, never written to disk, never logged and
never included in any output file. `pytest` needs neither key nor network.

---

## Layout

```
core/
  schema.py        four fact families; identity separate from value
  vocab.py         clinical vocabulary, alias-matching rules
  extract.py       note to facts. deterministic. one code path
  glossary.py      plain-language substitutions
  simplify.py      offline baseline, model-backed, and the test doubles
  diff.py          omission, corruption, fabrication, and the fidelity score
  loop.py          extract, simplify, re-extract, repair, cap at 3
  readability.py   Flesch-Kincaid plus the rare-term signal
  mutate.py        twelve families of injected error with known ground truth
  text.py          shared segmentation helpers
data/
  notes/           15 invented discharge notes
  gold/            hand-labelled facts, both rounds, and the labelling guide
  drug_names.txt   205 drug names from the FDA interaction tables
web/index.html     original left, verifier middle, rewrite right
docs/verifier.png  the screenshot above
eval.py            every number in this README
scripts/           the vocabulary invariant, and the web data builder
tests/             182 tests
```

### Why identity is separate from value

Every fact has an identity (the drug, the symptom, the activity) and a value
(the dose, the action, the duration). Two facts are the same fact when their
identities match, whatever their values say.

Without that split, a changed dose looks like one omission plus one
fabrication, and the most dangerous failure mode disappears into the least
dangerous counting. With it, halving a dose reports exactly one corruption on
the `dose` field, which is what the test asserts.

### Deliberate strictness

`"every 6 hours"` and `"four times daily"` are kept as different values. They
are not the same instruction: one means setting an alarm for 2am and the other
means meals and bedtime. A rewrite that swaps them is flagged, and that is
intended rather than a limitation.

Dropping `"as needed"` is a corruption of the frequency, not a wording change.
It turns an opioid taken when needed into one taken on a schedule.

Route is the one medication field treated as wording. "By mouth" dropped from a
tablet instruction is a style loss. Every other field is not.

---

## Data

Fifteen discharge notes, invented for this project and written in clinical
register: cholecystectomy, heart failure, pneumonia, new atrial fibrillation on
warfarin, appendectomy, DKA, knee replacement, pyelonephritis, COPD
exacerbation, caesarean delivery, cellulitis, upper GI bleed, pulmonary
embolism, CABG, concussion. Each one says `# synthetic` on its second line, and
a test checks that all fifteen still do.

**No real patient data, at any point.** Invented notes remove every privacy
question and cost nothing here, since what is measured is whether a rewrite
preserves facts, not whose facts they are.

The drug vocabulary is 205 names taken from the FDA's drug interaction tables,
a US government publication, shipped as `data/drug_names.txt` so the list can
be read rather than buried in code, plus a hand-written list of drugs that
appear on discharge paperwork and are not CYP substrates.

## How this was built

I built this with Claude, which wrote most of the code, the fifteen notes and
the first draft of this README. The gold labelling was done by a separate
Claude instance that was given the notes and the labelling guide and not shown
the extractor; its findings changed the schema three times.

Every fidelity score, sensitivity rate and readability number here is printed
by `python eval.py` from the code in this repository. None of it is estimated
or quoted from memory, and the one number I cannot reproduce is marked as such
in section 1.
