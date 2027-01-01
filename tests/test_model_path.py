"""The path that calls Claude, as far as it can be tested without a key.

A stand-in server on this machine answers the way the API does. Everything in
front of it is real: the official SDK, the request it builds, the stream it
reads. An earlier test replaced the SDK with an object that accepted anything,
and did not notice that the real one refused every request.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

pytest.importorskip("anthropic")

from core.loop import run
from core.simplify import ClaudeSimplifier, IncompleteRewrite, RecordedSimplifier
from core.text import strip_metadata

DATA = Path(__file__).resolve().parent.parent / "data"
NOTE = (DATA / "notes" / "dka.txt").read_text(encoding="utf-8")
REWRITE = strip_metadata((DATA / "rewrites" / "dka.txt").read_text(encoding="utf-8")).strip()


def events(text: str, stop: str):
    """One answer, in the pieces the API streams it in."""
    message = {"id": "msg_1", "type": "message", "role": "assistant", "content": [],
               "model": "stand-in", "stop_reason": None, "stop_sequence": None,
               "usage": {"input_tokens": 1, "output_tokens": 1}}
    yield {"type": "message_start", "message": message}
    if text:
        yield {"type": "content_block_start", "index": 0,
               "content_block": {"type": "text", "text": ""}}
        for start in range(0, len(text), 200):
            yield {"type": "content_block_delta", "index": 0,
                   "delta": {"type": "text_delta", "text": text[start:start + 200]}}
        yield {"type": "content_block_stop", "index": 0}
    yield {"type": "message_delta", "delta": {"stop_reason": stop, "stop_sequence": None},
           "usage": {"output_tokens": 1}}
    yield {"type": "message_stop"}


@pytest.fixture
def api(monkeypatch):
    """Starts the stand-in. `answers` are what it will say, `asked` what it got."""
    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"]))
            server.asked.append(json.loads(body))
            text, stop = server.answers.pop(0)
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            for event in events(text, stop):
                self.wfile.write(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n".encode())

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


def test_a_note_goes_through_the_real_sdk_and_back(api):
    api.answers = [(REWRITE, "end_turn")]
    outcome = run(NOTE, ClaudeSimplifier(), note_id="dka")
    assert outcome.converged
    assert outcome.best.text == REWRITE
    request = api.asked[0]
    assert request["stream"] is True
    assert "grade 6 reading level" in request["system"]
    assert "Insulin glargine 18 units" in request["messages"][0]["content"]


def test_it_sends_nothing_the_api_would_reject_and_no_file_headers(api):
    api.answers = [(REWRITE, "end_turn")]
    ClaudeSimplifier(effort="low").simplify(NOTE)
    request = api.asked[0]
    assert not {"temperature", "top_p", "top_k"} & set(request)
    assert request["output_config"] == {"effort": "low"}
    assert request["messages"][-1]["role"] == "user"
    assert "# synthetic" not in json.dumps(request)


def test_a_repair_shows_the_model_its_own_draft_and_the_complaint(api):
    halved = REWRITE.replace("inject 18 units", "inject 9 units")
    api.answers = [(halved, "end_turn"), (REWRITE, "end_turn")]
    outcome = run(NOTE, ClaudeSimplifier(), note_id="dka")
    assert [len(r.result.errors) for r in outcome.rounds] == [1, 0]
    original, draft, complaint = api.asked[1]["messages"]
    assert "18 units" in original["content"]
    assert (draft["role"], draft["content"]) == ("assistant", halved)
    assert "The dose for insulin glargine changed from 18 to 9." in complaint["content"]


HALF = REWRITE[:len(REWRITE) // 2]


@pytest.mark.parametrize("text,stop", [
    (HALF, "max_tokens"), (HALF, "model_context_window_exceeded"), (HALF, "pause_turn"),
    (HALF, None), ("", "refusal"), ("", "end_turn")])
def test_an_unfinished_answer_is_an_error_and_never_a_score(api, text, stop):
    api.answers = [(text, stop)]
    with pytest.raises(IncompleteRewrite):
        run(NOTE, ClaudeSimplifier(), note_id="dka")


def test_without_a_key_it_says_what_to_do(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="need no key"):
        ClaudeSimplifier()


# --- replaying what a model wrote ------------------------------------------

def test_recorded_rewrites_replay_round_by_round(tmp_path):
    (tmp_path / "dka.txt").write_text(
        "# note: dka\n" + REWRITE.replace("inject 18 units", "inject 9 units"))
    (tmp_path / "dka.2.txt").write_text("# note: dka\n" + REWRITE)
    recorded = RecordedSimplifier.from_folder(tmp_path)
    for _ in range(2):              # a second run starts from the first draft again
        outcome = run(NOTE, recorded, note_id="dka")
        assert [len(r.result.errors) for r in outcome.rounds] == [1, 0]


def test_an_empty_folder_is_not_a_perfect_score(tmp_path):
    with pytest.raises(FileNotFoundError):
        RecordedSimplifier.from_folder(tmp_path)
