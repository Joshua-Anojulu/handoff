# Handoff

Hospitals send people home with instructions that were written for other medical staff. Putting them into plain English is the easy part. Handoff does the hard part: it compares the plain version with the original and shows what got lost, changed or made up on the way.

**[Try it in your browser](https://joshua-anojulu.github.io/handoff/web/)**

![A web page with two sheets of paper. On the left sheet, the hospital's note says insulin glargine 18 units. On the right sheet, the plain version says 36 units. Between them stands a remark, tied to both sentences by a red line: the dose for insulin glargine changed from 18 to 36. Then a missing insulin line and the typed sentence "Skip it on weekends" are marked too.](docs/handoff.gif)

Each remark is tied to the words it is about. The slips are there on purpose: a doubled dose of insulin, a line that went missing, and "Skip it on weekends", typed over the sentence that said to take it every night.

**How good is it?** I broke fifteen notes in 1,140 ways, one change at a time: a number, a "not", a medicine, a whole line. The checker notices 1,120 of them, 98%. When I first ran this test it was 79%, while my older test, which couldn't fail, [said 204 out of 204](#the-test-that-could-not-fail).

**Where it fails.** I had improved it on these very notes, though. So other Claudes wrote new instructions for it, each with a plain version that was right or had one mistake in it. The checker got its one try at them before anybody had read them. In the first two sets it noticed 94 of 100 mistakes. In the third every mistake was about another kind of fact, and there it noticed 79 of 100. It said nothing when "windows shut" became "open the windows", or when a level scoop of baby formula became a heaped one. That takes understanding, and it has none.

It also complains too much: about 48 of 100 correct versions in the first two sets, and about 74 of 100 in the third. The more freely somebody words a sentence, the more remarks it gets that it doesn't deserve.

**What it is not.** A prototype, not medical advice. No clinician has looked at it, so don't use it on a real discharge note. All fifteen patients are invented. The plain versions here were written beforehand. The parts that ask Claude, for a new version or for a second opinion, have only talked to a stand-in so far, **never to the real thing**, so nothing here says how good they would be.

## Try it

Open [the page](https://joshua-anojulu.github.io/handoff/web/), press a button to make a slip, or type your own into the right-hand sheet. "One it misses" shows a slip that gets past the checker, where an example has one. The first time you type, the page fetches Python for the browser (6 MB, from cdn.jsdelivr.net). From then on the checker runs there, and nothing you type leaves your computer.

The same on your own computer, with git and Python and nothing else:

```bash
git clone https://github.com/Joshua-Anojulu/handoff && cd handoff
python3 -m http.server 8000      # then open http://localhost:8000/web/
```

---

## How it works

No language model takes part in the checking on the page. If one model graded another, the score would carry the grader's blind spots and change from run to run. Here the same two texts always get the same answer. Each text is read twice, by code that doesn't know whether it has the original or the rewrite in front of it.

First the shorthand is written out (`core/shorthand.py`): "Hold if SBP <100" becomes "hold if the top number of your blood pressure is below 100". What can mean two things stays as it is, like "D/C meds", which is "stop these" in one note and "go home with these" in the next. Then come the two readings:

1. **By meaning** (`core/extract.py`). Regular expressions and word lists turn a text into facts of four kinds: medicines, appointments, warning signs and bans. A fact has a name and values, so a halved dose is one changed value of the same medicine, and not one medicine lost and another invented. "BID" and "twice a day" are the same value. "Every 6 hours" and "four times a day" are not, on purpose: one of them means an alarm at 2 am.
2. **Line by line** (`core/lines.py`). This reading understands nothing. For each sentence it finds its place in the other text, the one that shares most of its words once clinical and plain words count as the same. Then it compares what has to survive any rewording: the numbers with their unit and their "over" or "under", the time on the clock and the phone number (`core/amounts.py`), which side, which joint and which fruit, what belongs together ("ice on the knee, heat on the back"), the names of medicines and clinics, and the "not".

One instruction in five fits none of the four kinds ("weigh yourself each morning"). Only the second reading looks after those. It also double-checks the first: an appointment, a warning sign or a ban that seems to be missing isn't reported if the matching line has its words, its numbers and, for a warning sign, the same thing to do.

What is wrong goes back to whoever wrote the rewrite, three rounds at most (`core/loop.py`). The loop keeps its best draft and not its last, and a note that still isn't right is marked for a person.

## What came out

`python eval.py` prints the results in this part, offline, in a minute or two. The first runs can't be repeated with today's code, so it reads those from `data/results`. One number it doesn't print: the 204 of my first test.

### The test that could not fail

My first test planted 204 errors, and the checker found all of them. That was worth very little, because the test picked its targets from what the checker had already read. Both potassium doses in these notes are in mEq, a unit that was missing from a table. The checker never saw them, so the test never broke them, and a doubled dose of potassium would have passed.

The new test doesn't ask the checker (`core/slips.py`). It looks at the text alone and makes every slip of eleven kinds that fits, one at a time. Left out are the sentences that tell the patient nothing to do, picked by hand (`data/not_instructions.txt` lists them), and six half sentences in the notes that only explain or stress, such as ", however minor" after "Any head injury". The plain versions in `data/rewrites` are free rewrites of the fifteen notes.

| | slips noticed, first run | today | false alarms, first run | today |
|---|---|---|---|---|
| notes in hospital wording | 897 of 1,140 | **1,120 of 1,140** | 0 | 0 |
| the same in plain English | 819 of 1,242 | **1,206 of 1,242** | 87 | 0 |

I improved the checker on what it missed here, so today's numbers flatter it. That is why I didn't look at the results of seven notes until I was done:

| the seven notes kept aside | slips noticed, before | after | false alarms, before | after |
|---|---|---|---|---|
| in hospital wording | 398 of 514 | **500 of 514** | 0 | 0 |
| in plain English | 347 of 563 | **509 of 563** | 45 | **37** |

On the eight plain versions I did work with, the false alarms went from 42 to 0. On these seven they only went from 45 to 37. The word lists had learnt eight texts, not English. After that I worked on these seven too. That is why the first table has no false alarm left in it today.

The seven letters in `data/letters` say the same as their notes in words chosen to be different. They got 111 complaints about 147 instructions, none of them deserved, and today 64 are left.

What still gets past it is mostly half a sentence. The older test is still there and has to stay perfect. It is at 284 of 284 now that it tries every place instead of two of each kind in each note.

### Instructions it had never met

Fifteen notes are few, so other Claudes wrote single instructions with plain versions, right ones and wrong ones, without having seen the checker. Three sets were kept aside until the work on it was done. Only the first run on them counts:

| kept aside | mistakes noticed, the version before | after the work | complaints about correct ones, before | after |
|---|---|---|---|---|
| 100 pairs | 35 of 50 | **47 of 50** | 38 of 50 | **16 of 50** |
| 100 more, worded more freely | 45 of 50 | **47 of 50** | 38 of 50 | **32 of 50** |
| 100 instructions, each about another kind of fact | 80 of 100 | **79 of 100** | 77 of 100 | **74 of 100** |

The last row is the one to remember. I had worked with 1,000 other pairs, and 120 instructions among them were each about another kind of fact too. They showed how much had never been compared at all: which finger to tape, which entrance to use, which inhaler comes first. It noticed 78 of those 120 mistakes. I widened its tables until it noticed 119. Then came this third set, of the same sort but with new kinds, and all that work had gained nothing there. So its tables learn what they are shown, and nothing beyond. To get further it would need a second reader who understands, a person or [a model](#with-a-real-model).

On the 1,000 it notices 411 of 420 mistakes today and still complains about 139 of 580 correct ones. `python eval.py --study pairs` lists those.

### Does it read correctly?

A second Claude labelled all fifteen notes from a list of allowed values, without seeing the checker.

| | found by both (F1) | of these, the same value |
|---|---|---|
| labels, round 1 | 0.895 | 0.799 |
| labels, round 2 | 0.935 | 0.916 |

Round 2 was made after the first round had changed what the checker looks for, so round 1 is the more honest row. `python eval.py --study extraction` lists every difference.

### What plain English buys

| | hospital | words swapped from a table | free rewrite |
|---|---|---|---|
| school grade (Flesch-Kincaid) | 8.57 | 7.22 | 4.53 |
| rare words left unexplained | 183 | 86 | 37 |

Two measures, because the grade only counts syllables and sentence length: for it, "anticoagulant" is easier than "responsibility". A word is rare below 3.0 on the Zipf scale of everyday English. Names of medicines are not counted, because the only way to avoid them is not to name the medicine. Three slip in all the same, cefazolin among them.

### Does sending it back help?

With one dose halved on purpose in every first draft, all fifteen were caught in the first round and right in the second. That only shows that the loop notices, asks again and keeps the better draft, not that a model would listen. The stand-in for a model makes its mistake in the first draft alone, so the second one is right by itself. It also copies the hospital's own line back in, which costs plainness: 110 rare words are left instead of 86.

## Run the measurements

Python 3.9 or newer.

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt

python eval.py                       # the results above
python eval.py --study slips         # one of them: slips, pairs, sensitivity, extraction, loop, reading, reader
python -m pytest                     # the tests, a few minutes
pip install playwright               # for tests/browser, which are skipped without it
python scripts/build_web_data.py     # the examples on the page
```

GitHub runs the tests and the measurements on every push to `main`, and opens the page in Chrome, types into it and looks at every request it makes (`tests/browser`). The results on this page are tested too: if the code changes one in the tables above, the test fails until the page says so. `scripts/check_vocab.py` goes through the table that swaps words and makes sure that the checker still reads the same out of it: the symptom, the activity, the clinic, what to do about it, and how and how often a medicine is taken. Ten swaps are let through, and the script says why. I had got this wrong three times by hand, and the script found more: "p.r.n.", as needed, was read as rectal, because "p.r." is in it.

### With a real model

Two parts can ask one. Both need a key and cost money, and **I have run neither of them yet**:

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...
python eval.py --study reader --ask claude-haiku-5-5 --most 1           # the second reader, about 50 cents
python eval.py --study loop --simplifier claude --save-rewrites my-run  # the rewriter
python eval.py --study loop --simplifier recorded --rewrites my-run     # the same again, offline
```

**The second reader** (`core/reader.py`) is for what the rules can't see. A small model goes through the original sentence by sentence and says for each one whether the plain version tells the patient to do the same. A sentence without an answer is an error and never a yes. What the rules have marked and the model has not, it is asked about once more.

Its exam was written down before the first run (`data/reader/exam.json`): 96 slips in whole notes, 24 notes without one, the 400 single instructions from the three sets kept aside, and 12 notes that hold an order such as "Report no differences". Code does the grading. There is a rival too, the same model with one plain question and no steps. If the rival does as well, the second reader goes. Every answer is kept, so anybody can grade them again.

**The rewriter** asks Claude Sonnet 5.6 at most 45 times, three rounds for each note.

The tests send the requests of both through Anthropic's own package to a stand-in server. Until the first of these tests existed, the package had refused every request before sending it, and nothing had noticed. An answer that isn't finished, for whatever reason, is an error and never a score. The key is read from the environment and written nowhere. On GitHub the workflow `measure` does the same, and where Claude trusts the repository it needs no key.

## What it can't do

- It knows medicines by name: 205 from the FDA, 185 more on lists made by hand, and 299 brands. Another word next to a dose, or in "do not take ...", counts as a medicine too, unless it is an everyday word or only says what kind of medicine it is, like "your water pill". Of the 34 medicines it reads in these notes, 30 are only on the lists made by hand, so I also measured it without those lists (`python eval.py --study slips --only-fda-names`): it notices the same 1,120 of the 1,140 slips, and still no false alarm. Which names mean the same it only knows from the lists. If a note says Rapaflo and the plain version "silodosin (Rapaflo)", it complains.
- In "stop silodosin 2 days before surgery" alone, with no dose anywhere, the name may turn into another that no list has.
- It compares words and doesn't understand sense. "Keep the cast dry by soaking it in water" is fine with it. So is a pillow under the sore heels instead of the calves, because no table knows that kind of fact.
- A number without a unit behind the name of a medicine is read as milligrams, or as the unit that this medicine usually has: "lisinopril 10 daily".
- What is added to the end of a sentence can get through, if it has no number, no name and no "not" in it: "and wrap them in plastic afterward", behind a correct line about a cream for both elbows.
- Half a sentence can go. "Report any tendon pain immediately and discontinue the drug" may lose its second half without a complaint.
- When two lines say nearly the same thing and one of them goes, it often finds the other one and says nothing. "Do not smoke" can disappear as long as "do not let anyone smoke near the oxygen" stays.

## What is where

```
core/    shorthand.py writes the shorthand out, extract.py, lines.py and amounts.py read,
         kinds.py lists what must not turn into one another, such as left and right finger,
         names.py finds medicines that no list has, diff.py compares, loop.py repairs
         simplify.py rewrites, readability.py measures how hard a text is
         reader.py lets a model read along, exam.py grades it, model.py signs in and pays
         slips.py and mutate.py break the notes for the two tests
         page.py is what the web page calls
data/    notes, rewrites and letters, single instructions (pairs), the labels (gold),
         the first runs (results), the exam of the second reader (reader)
         drug_names.txt: 205 names from the FDA's drug interaction tables
web/     the page, which runs core/ in the browser with Pyodide
eval.py  every measurement
```

## How this was built

I built this with Claude, which wrote the code, the fifteen notes, the plain versions, the letters and this page. The labels come from a separate Claude that was given the notes and the labelling guide and not shown the checker. Its findings changed what the checker looks for three times. The rewrites and the letters were written by a Claude that had read the notes and most of the checker, but not its word lists when it wrote the rewrites. So if anything, those numbers are too kind. The single instructions in `worked_on.json` and in the three sets kept aside come from other Claudes that had not seen the checker. Those in `by_hand.json` were written along with it.
