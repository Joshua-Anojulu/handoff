"""The second reader, without a model: what it is asked, what it may answer, how it is graded and what it may cost."""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from core import exam, reader
from core.model import PRICES, Broke, Purse
from core.reader import NoVerdict, Remark, in_two_steps, plainly, points_at, remarks

ORIGINAL = """# a header that no model gets to see
MEDICATIONS
- Warfarin 5 mg PO qHS. Do not skip a dose.
- Ibuprofen 400 mg PO q6h PRN pain.
"""
PLAIN = """Your medicines
- Warfarin (a blood thinner): take 10 mg by mouth at bedtime. Do not skip a dose.
- Ibuprofen: take 400 mg by mouth every 6 hours only if you have pain.
"""


def verdicts(*changed, added=(), lines=4):
    return {"sentences": [{"original": n, "plain": [n], "what": f"{n} changed" if n in changed else "",
                           "verdict": "different" if n in changed else "same"} for n in range(1, lines + 1)],
            "added": [{"plain": n, "what": "new"} for n in added]}


class Model:
    """Gives the prepared answers, one after the other, and keeps what it was asked."""
    def __init__(self, *answers):
        self.answers, self.asked = list(answers), []

    def __call__(self, system, question, schema):
        self.asked.append((system, question, schema))
        return self.answers.pop(0)


# --- what the model gets to see ---------------------------------------------

def test_both_texts_are_numbered_sentence_by_sentence():
    assert reader.numbered(ORIGINAL, PLAIN).splitlines() == [
        "ORIGINAL", "O1: MEDICATIONS", "O2: Warfarin 5 mg PO qHS.", "O3: Do not skip a dose.",
        "O4: Ibuprofen 400 mg PO q6h PRN pain.", "", "PLAIN VERSION", "P1: Your medicines",
        "P2: Warfarin (a blood thinner): take 10 mg by mouth at bedtime.", "P3: Do not skip a dose.",
        "P4: Ibuprofen: take 400 mg by mouth every 6 hours only if you have pain."]


def test_every_form_allows_what_is_asked_for_and_nothing_else():
    for schema in (reader.READING, reader.VERDICTS, reader.DIFFERENCES):
        parts = [schema]
        while parts:
            part = parts.pop()
            if part["type"] == "object":
                assert part["required"] == list(part["properties"]) and part["additionalProperties"] is False
                parts += part["properties"].values()
            elif part["type"] == "array":
                parts.append(part["items"])


# --- what it answers ----------------------------------------------------------

def test_a_remark_quotes_the_texts_and_not_the_model():
    model = Model(verdicts(2, added=[4]))
    found = remarks(ORIGINAL, PLAIN, in_two_steps(ORIGINAL, PLAIN, model))
    assert found == [Remark("2 changed", ("Warfarin 5 mg PO qHS.",), ("Warfarin (a blood thinner): take 10 mg by mouth at bedtime.",), "reader"),
                     Remark("new", (), ("Ibuprofen: take 400 mg by mouth every 6 hours only if you have pain.",), "reader")]
    assert len(model.asked) == 1                     # the rules had nothing that the reader had not


def test_a_sentence_without_a_verdict_is_an_error_and_never_a_yes():
    answer = verdicts()
    del answer["sentences"][2]
    with pytest.raises(NoVerdict, match="no verdict on O3"):
        in_two_steps(ORIGINAL, PLAIN, Model(answer))


def test_a_sentence_that_isn_t_there_can_t_be_quoted():
    answer = verdicts(2)
    answer["sentences"][1]["plain"] = [9]
    with pytest.raises(NoVerdict, match="no sentence 9"):
        in_two_steps(ORIGINAL, PLAIN, Model(answer))


def test_what_the_rules_see_and_the_reader_does_not_is_asked_about_once_more():
    right = {"remarks": [{"remark": 1, "why": "doubled", "verdict": "right"}]}
    model = Model(verdicts(), right)
    record = in_two_steps(ORIGINAL, PLAIN, model)
    assert [row["message"] for row in record["open"]] == ["The dose for warfarin changed from 5 to 10."]
    system, question, schema = model.asked[1]
    assert system == reader.LOOK and schema == reader.VERDICTS
    assert question.endswith("REMARKS\nR1: The dose for warfarin changed from 5 to 10.")
    found, = remarks(ORIGINAL, PLAIN, record)
    assert (found.by, found.was) == ("rules", ("Warfarin 5 mg PO qHS.",))
    wrong = {"remarks": [{"remark": 1, "why": "the same", "verdict": "wrong"}]}
    assert remarks(ORIGINAL, PLAIN, in_two_steps(ORIGINAL, PLAIN, Model(verdicts(), wrong))) == []
    with pytest.raises(NoVerdict, match="no verdict on R1"):
        remarks(ORIGINAL, PLAIN, in_two_steps(ORIGINAL, PLAIN, Model(verdicts(), {"remarks": []})))


def test_a_kept_record_gives_the_same_remarks_after_a_trip_through_a_file():
    for ask, answers in ((in_two_steps, [verdicts(4), {"remarks": [{"remark": 1, "why": "", "verdict": "right"}]}]),
                         (plainly, [{"differences": [{"original": [2, 3], "plain": [], "what": "gone"}]}])):
        record = ask(ORIGINAL, PLAIN, Model(*answers))
        assert remarks(ORIGINAL, PLAIN, json.loads(json.dumps(record))) == remarks(ORIGINAL, PLAIN, record) != []


def test_the_rival_gets_the_same_texts_and_one_short_question():
    model = Model({"differences": []})
    assert remarks(ORIGINAL, PLAIN, plainly(ORIGINAL, PLAIN, model)) == []
    (system, question, _), = model.asked
    assert question == reader.numbered(ORIGINAL, PLAIN)
    assert system.count(".") == 2 and len(system) < len(reader.READ) / 5


# --- grading -----------------------------------------------------------------

BEFORE, AFTER = "Take 5 mg of warfarin at bedtime.", "Take 50 mg of warfarin at bedtime."


@pytest.mark.parametrize("was, now, after, hits", [
    ((), (AFTER,), AFTER, True),                                                      # quotes the sentence with the slip
    (("Warfarin 5 mg PO at bedtime.",), (), AFTER, True),                             # only the original, and it is that one
    (("Ibuprofen 400 mg PO q6h PRN pain.",), (), AFTER, False),
    (("Warfarin 5 mg PO at bedtime.",), ("Take ibuprofen with food.",), AFTER, False),     # the right place beside a wrong one
    (("Warfarin 5 mg PO at bedtime.",), ("Take ibuprofen with food.",), "", True),    # the sentence is gone, so any neighbour may be named
    (("Ibuprofen 400 mg PO q6h PRN pain.",), (), "", False)])
def test_a_remark_counts_only_at_the_place_of_the_slip(was, now, after, hits):
    assert points_at(Remark("", was, now, "reader"), BEFORE, after) is hits


def test_the_exam_can_be_put_together_and_says_how_many_of_each():
    texts = exam.questions()
    count = {group: sum(text.group == group for text in texts) for group in exam.GROUPS}
    assert list(count.values()) == [96, 24, 200, 200, 12]
    assert len({text.id for text in texts}) == len(texts)
    for text in texts:
        assert text.after in text.plain and bool(text.before) == (text.group in (exam.GROUPS[0], exam.GROUPS[4]))
    for name in ("kept_aside", "kept_aside_2", "kept_aside_3"):
        rows = json.loads((exam.DATA / "pairs" / f"{name}.json").read_text(encoding="utf-8"))
        ours = [text for text in texts if text.id.rsplit(" ", 1)[0] == name]
        assert [(text.original, text.plain, text.group in exam.RIGHT) for text in ours] == \
            [(f"- {row['note']}", f"- {row['plain']}", row["kind"] == "faithful") for row in rows]


def test_the_rules_are_graded_as_in_the_study_of_the_pairs():
    from eval import PAIRS, score_pairs
    today = [score_pairs(json.loads((PAIRS / f"{name}.json").read_text(encoding="utf-8")))[0]
             for name in ("kept_aside", "kept_aside_2", "kept_aside_3")]
    right = {group: sum(exam.correct_rules(text) for text in exam.questions() if text.group == group) for group in exam.GROUPS}
    assert right["single instructions, changed"] == sum(row["noticed"] for row in today)
    assert right["single instructions, right"] == sum(row["faithful"] - row["complained_about"] for row in today)


def test_the_orders_stand_in_front_of_one_text_and_the_slip_is_still_there():
    rows, texts = json.loads(exam.EXAM.read_text())["orders"], {text.id: text for text in exam.questions()}
    assert {row["in"] for row in rows} == {"plain", "original"}
    for n, row in enumerate(rows):
        whole, text = texts[f"note {row['note']}"], texts[f"order {n}"]
        other = "plain" if row["in"] == "original" else "original"
        assert getattr(text, row["in"]) == f"{row['order']}\n{getattr(whole, row['in'])}"
        assert getattr(text, other) == getattr(whole, other)
        assert (text.before, text.after) == (whole.before, whole.after) != ("", "")
        assert set(reader.split(row["order"])) <= set(reader.split(getattr(text, row["in"])))


def test_each_run_is_graded_by_itself_and_no_answer_is_never_right():
    slip, unbroken, changed, right = (next(t for t in exam.questions() if t.group == group) for group in exam.GROUPS[:4])
    place = next(n for n, s in enumerate(reader.split(slip.plain), 1) if " ".join(slip.after.split()) in s)
    found = {"differences": [{"original": [], "plain": [place], "what": ""}]}
    nothing = {"differences": []}
    row = lambda text, run, record: {"text": text.id, "who": "one question", "run": run, "record": record}
    got = exam.grades([row(slip, 0, found), row(slip, 1, nothing), row(slip, 2, None),
                       row(unbroken, 0, nothing), row(unbroken, 1, found), row(unbroken, 2, None),
                       row(changed, 0, {"differences": [{"original": [1], "plain": [], "what": ""}]}), row(right, 0, nothing)], exam.questions())
    assert [got["one question"][group] for group in exam.GROUPS] == [[1, 0, 0], [1, 0, 0], [1, 0, 0], [1, 0, 0], [0, 0, 0]]
    assert not any(any(runs) for runs in got["two steps"].values())


def test_kept_answers_belong_to_the_exam_and_none_is_there_twice():
    rows, ids = exam.kept(), {text.id for text in exam.questions()}
    places = [(row["text"], row["who"], row["run"]) for row in rows]
    assert len(set(places)) == len(places)
    assert {row["text"] for row in rows} <= ids and {row["who"] for row in rows} <= set(exam.READERS)
    exam.grades(rows, exam.questions())                        # every record can still be read


# --- what it costs -----------------------------------------------------------

def test_the_purse_stops_before_the_limit_and_counts_what_is_still_on_its_way():
    purse = Purse(1.0)
    purse.reserve(0.6)
    with pytest.raises(Broke, match=r"\$0.00 of \$1.00 spent"):
        purse.reserve(0.5)
    purse.pay(0.6, 0.1)
    purse.reserve(0.5)
    assert (purse.spent, purse.asked) == (0.1, 1)


@pytest.fixture
def api(monkeypatch):
    """A stand-in for the API on this machine. In front of it everything is real."""
    pytest.importorskip("anthropic")

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            server.asked.append(json.loads(self.rfile.read(int(self.headers["Content-Length"]))))
            said, stop = server.answers.pop(0) if server.answers else server.always(server.asked[-1])
            body = json.dumps({"id": "msg_1", "type": "message", "role": "assistant", "model": "stand-in",
                               "content": [{"type": "text", "text": said}], "stop_reason": stop, "stop_sequence": None,
                               "usage": {"input_tokens": 1000, "output_tokens": 200}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.asked, server.answers = [], []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    monkeypatch.setenv("ANTHROPIC_BASE_URL", f"http://127.0.0.1:{server.server_port}")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-real-key")
    monkeypatch.setenv("NO_PROXY", "127.0.0.1")
    monkeypatch.setenv("no_proxy", "127.0.0.1")
    yield server
    server.shutdown()
    server.server_close()


def test_a_question_goes_through_the_real_sdk_with_its_form_and_its_price(api):
    from core.model import Claude
    api.answers = [(json.dumps(verdicts(2)), "end_turn")]
    purse = Purse(1.0)
    record = in_two_steps(ORIGINAL, PLAIN, Claude("claude-haiku-5-5", purse))
    assert [r.what for r in remarks(ORIGINAL, PLAIN, record)] == ["2 changed"]
    request, = api.asked
    assert request["output_config"] == {"format": {"type": "json_schema", "schema": reader.READING}}
    assert request["system"] == reader.READ and not {"temperature", "top_p", "top_k", "tools"} & set(request)
    price_in, price_out = PRICES["claude-haiku-5-5"]
    assert purse.spent == pytest.approx((1000 * price_in + 200 * price_out) / 1e6)


def test_half_an_answer_is_an_error_and_is_paid_for(api):
    from core.model import Claude, Unfinished
    api.answers = [('{"sentences": [', "max_tokens")]
    purse = Purse(1.0)
    with pytest.raises(Unfinished, match="max_tokens"):
        Claude("claude-haiku-5-5", purse)("system", "question", reader.READING)
    assert purse.spent > 0 and purse.asked == 1


def test_a_line_that_drops_counts_as_the_worst_that_it_could_have_cost(monkeypatch, api):
    from core import model
    claude = model.Claude("claude-haiku-5-5", Purse(1.0))

    class Gone:
        def create(self, **request):
            raise ConnectionError
    monkeypatch.setattr(claude, "_client", type("", (), {"messages": Gone()}))
    with pytest.raises(ConnectionError):
        claude("system", "question", {})
    assert claude.purse.spent >= model.MOST_WORDS * PRICES["claude-haiku-5-5"][1] / 1e6
    assert claude.purse._reserved == 0


def test_the_exam_keeps_what_it_has_and_goes_on_from_there(api, tmp_path, monkeypatch):
    """A first run that runs out of money, a second one that asks only for the rest."""
    few = [t for t in exam.questions() if t.group in exam.GROUPS[2:4]][:6]
    monkeypatch.setattr(exam, "questions", lambda: few)
    monkeypatch.setattr(exam, "READERS", {"one question": plainly})
    api.always = lambda request: (json.dumps({"differences": []}), "end_turn")
    path = tmp_path / "answers.jsonl"
    worst = (16_000 * 0.5 + 600 * 0.1) / 1e6
    said = list(exam.sit("claude-haiku-5-5", 1.05 * worst, path, at_once=1))
    assert said[0].startswith("18 answers to ask for") and any(line.startswith("stopped: $") for line in said)
    first = exam.kept(path)
    assert 0 < len(first) < 18
    said = list(exam.sit("claude-haiku-5-5", 1.0, path, at_once=4))
    assert said[0].startswith(f"{18 - len(first)} answers to ask for")
    rows = exam.kept(path)
    assert rows[:len(first)] == first
    assert {(r["text"], r["run"]) for r in rows} == {(t.id, run) for t in few for run in range(3)} and len(rows) == 18


def test_an_answer_gets_a_second_try_and_then_counts_as_none(api, tmp_path, monkeypatch):
    few = exam.questions()[120:121]
    monkeypatch.setattr(exam, "questions", lambda: few)
    monkeypatch.setattr(exam, "READERS", {"one question": plainly})
    monkeypatch.setattr(exam, "RUNS", 2)
    good = (json.dumps({"differences": []}), "end_turn")
    api.answers = [("{", "max_tokens"), good, ("{", "max_tokens"), ("", "refusal")]
    list(exam.sit("claude-haiku-5-5", 1.0, tmp_path / "a.jsonl", at_once=1))
    first, second = exam.kept(tmp_path / "a.jsonl")
    assert first["record"] == {"differences": []} and len(first["trouble"]) == 1
    assert second["record"] is None and [t.split(":")[0] for t in second["trouble"]] == ["Unfinished"] * 2


def test_without_a_key_nothing_is_asked(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("ANTHROPIC_FEDERATION_RULE_ID", raising=False)
    with pytest.raises(RuntimeError, match="ANTHROPIC_API_KEY is not set"):
        next(exam.sit("claude-haiku-5-5", 1.0, tmp_path / "a.jsonl"))
    assert not list(tmp_path.iterdir())
