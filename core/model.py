"""The only place that signs in to Claude and pays for an answer.

Nothing in the checker, the web page or `eval.py` without options comes here.
Two things do, and both only when somebody asks for it: the rewriter in
`core/simplify.py` and the second reader in `core/reader.py`.

`Purse` stops before the limit and not after it: a question is asked only if
its worst case still fits. A dropped line counts as the worst case, because
nobody knows what it cost.
"""
from __future__ import annotations

import json
import os
import threading
import urllib.request
from dataclasses import dataclass, field

# Dollars for a million tokens, in and out, read on 29 December 2026 at
# platform.claude.com/docs/en/about-claude/pricing. Haiku 5.5 costs five times
# as much from 100,000 tokens in one question on. Nothing here comes near that.
PRICES = {"claude-haiku-5-5": (0.10, 0.50), "claude-sonnet-5-6": (2.00, 10.00),
          "claude-opus-5-6": (4.00, 20.00)}
LONGEST = 100_000
MOST_WORDS = 16_000                     # tokens in one answer at most, thinking included


class Broke(RuntimeError):
    """The next answer could cost more than what is left."""


class Unfinished(RuntimeError):
    """The answer broke off or was refused. It is never read as far as it goes."""


@dataclass
class Purse:
    most: float
    spent: float = 0.0
    asked: int = 0
    _reserved: float = 0.0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def reserve(self, worst: float) -> None:
        with self._lock:
            if self.spent + self._reserved + worst > self.most:
                raise Broke(f"${self.spent:.2f} of ${self.most:.2f} spent, and the next answer "
                            f"could cost ${worst:.3f}")
            self._reserved += worst

    def pay(self, worst: float, paid: float) -> None:
        with self._lock:
            self._reserved -= worst
            self.spent += paid
            self.asked += 1


def _word_of_github() -> str:
    """GitHub vouches for this repository, so no key has to be kept anywhere."""
    request = urllib.request.Request(
        os.environ["ACTIONS_ID_TOKEN_REQUEST_URL"] + "&audience=https://api.anthropic.com",
        headers={"Authorization": f"Bearer {os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN']}"})
    with urllib.request.urlopen(request, timeout=30) as answer:
        return json.load(answer)["value"]


def client():
    """Signed in with the key in ANTHROPIC_API_KEY, or without one in a GitHub
    job that Claude trusts (.github/workflows/measure.yml). The key is never
    written to disk, logged or put into an output file."""
    if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_FEDERATION_RULE_ID")):
        raise RuntimeError("ANTHROPIC_API_KEY is not set. The checker, --simplifier glossary "
                           "and --simplifier recorded need no key.")
    try:
        import anthropic
    except ImportError as exc:                          # pragma: no cover
        raise RuntimeError("this needs one more package: pip install anthropic") from exc
    if os.environ.get("ANTHROPIC_API_KEY"):
        return anthropic.Anthropic(max_retries=6)
    from anthropic.lib.credentials import WorkloadIdentityCredentials
    return anthropic.Anthropic(max_retries=6, credentials=WorkloadIdentityCredentials(
        identity_token_provider=_word_of_github,
        federation_rule_id=os.environ["ANTHROPIC_FEDERATION_RULE_ID"],
        organization_id=os.environ["ANTHROPIC_ORGANIZATION_ID"],
        service_account_id=os.environ.get("ANTHROPIC_SERVICE_ACCOUNT_ID") or None,
        workspace_id=os.environ.get("ANTHROPIC_WORKSPACE_ID") or None))


class Claude:
    """Asks one question and gets an answer in the form that was asked for."""

    def __init__(self, model: str, purse: Purse, effort: str | None = None) -> None:
        self.model, self.purse, self.effort = model, purse, effort
        self._client = client()

    def __call__(self, system: str, question: str, schema: dict) -> dict:
        price_in, price_out = PRICES[self.model]
        # No text here comes near two letters a token, so this is more than it can be.
        longest = (len(system) + len(question) + len(json.dumps(schema))) / 2
        if longest > LONGEST:
            raise ValueError("this question is so long that the price would be another one")
        worst = paid = (price_in * longest + price_out * MOST_WORDS) / 1e6
        form = {"format": {"type": "json_schema", "schema": schema}}
        self.purse.reserve(worst)
        try:
            answer = self._client.messages.create(
                model=self.model, max_tokens=MOST_WORDS, system=system,
                messages=[{"role": "user", "content": question}],
                output_config=form | ({"effort": self.effort} if self.effort else {}))
            paid = (price_in * answer.usage.input_tokens + price_out * answer.usage.output_tokens) / 1e6
        finally:
            self.purse.pay(worst, paid)
        if answer.stop_reason != "end_turn":
            raise Unfinished(f"the answer is not finished (stop_reason={answer.stop_reason})")
        return json.loads("".join(block.text for block in answer.content if block.type == "text"))
