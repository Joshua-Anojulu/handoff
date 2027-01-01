"""The page as a visitor has it: in Chrome, with the checker running inside.

    pip install playwright
    python -m pytest tests/browser

It uses the Chrome that is installed. CHROME_PATH names another one, and PYODIDE_DIR a folder with
Pyodide in it for a machine that can't reach cdn.jsdelivr.net.
"""
from __future__ import annotations

import functools
import os
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

playwright = pytest.importorskip("playwright.sync_api") if not os.environ.get("CI") \
    else __import__("playwright.sync_api").sync_api

ROOT = Path(__file__).resolve().parents[2]
CDN = "https://cdn.jsdelivr.net/pyodide/"
TYPED = "Skip it on weekends."


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def page():
    """The open page. `page.sent` holds every request it has made, with what was in it."""
    server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=ROOT))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    path = os.environ.get("CHROME_PATH")
    with playwright.sync_playwright() as p:
        browser = p.chromium.launch(**({"executable_path": path} if path else {"channel": "chrome"}))
        page = browser.new_page(reduced_motion="reduce")      # or a click lands where the button was before the page scrolled
        page.sent, page.problems = [], []
        page.on("request", lambda r: page.sent.append((r.url, r.post_data or "")))
        page.on("websocket", lambda ws: page.sent.append((ws.url, "a WebSocket")))
        page.on("pageerror", lambda error: page.problems.append(str(error)))
        if folder := os.environ.get("PYODIDE_DIR"):
            page.route(CDN + "**", lambda route: route.fulfill(path=Path(folder) / route.request.url.split("/")[-1]))
        page.goto(f"http://127.0.0.1:{server.server_port}/web/")
        page.wait_for_selector("#remarks li")
        yield page
        browser.close()
    server.shutdown()


def hosts(page) -> set[str]:
    return {url.split("/")[2].split(":")[0] for url, _ in page.sent}


def test_it_opens_on_a_slip_that_was_caught(page):
    assert page.inner_text("#verdict").startswith("One thing does not match")
    assert page.problems == []


def test_every_button_makes_its_own_slip_and_none_needs_the_network(page):
    before = len(page.sent)
    buttons = page.query_selector_all("#slips button")
    assert len(buttons) == 9
    texts, shown = set(), page.input_value("#rewrite")
    for button in buttons[1:] + buttons[:1]:      # the page opens as if the first had been pressed
        button.click()
        text = page.input_value("#rewrite")
        assert text != shown and text not in texts and page.inner_text("#remarks").strip(), button.inner_text()
        texts.add(text)
        shown = text
    assert len(page.sent) == before
    assert hosts(page) == {"127.0.0.1"}
    assert page.problems == []


LOOSE = """() => { const desk = document.querySelector('#desk').getBoundingClientRect();
  const starts = [...document.querySelectorAll('#threads path')].map(p => +p.getAttribute('d').slice(1).split(/[, ]/)[1]);
  return [...document.querySelectorAll('#remarks li')].filter(li => {
    const y = li.getBoundingClientRect().top - desk.top + 22; return !starts.some(s => Math.abs(s - y) < 1); }).map(li => li.innerText) }"""


def test_a_thread_leads_from_every_remark_to_its_words(page):
    """Two remarks on one sentence share its mark, and both are tied to it. In all fifteen notes."""
    page.set_viewport_size({"width": 1280, "height": 900})
    loose, seen = [], 0
    for note in page.eval_on_selector_all("#note option", "all => all.map(one => one.value)"):
        page.select_option("#note", note)
        for button in page.query_selector_all("#slips button"):
            button.click()
            loose += [f"{note}, {button.inner_text()}: {remark}" for remark in page.evaluate(LOOSE)]
            seen += page.locator("#remarks li").count()
    assert seen > 150 and loose == []


def test_what_is_typed_is_checked_here_and_sent_nowhere(page):
    page.select_option("#note", "dka")
    page.click("#back") if page.is_visible("#back") else None
    text = page.input_value("#rewrite")
    assert "18 units" in text
    page.fill("#rewrite", text.replace("18 units", "36 units") + "\n- Take lovastatin every morning.\n- " + TYPED)
    page.wait_for_function("document.querySelector('#remarks').innerText.includes('from 18 to 36')", timeout=90_000)
    assert TYPED in page.inner_text("#remarks")
    # Only the FDA's list has this one, and without a dose only a list can tell. The page loads it by itself.
    assert "Lovastatin is not in the original." in page.inner_text("#remarks")
    assert hosts(page) == {"127.0.0.1", "cdn.jsdelivr.net"}
    assert not [url for url, body in page.sent if "weekends" in url + body]

    before = len(page.sent)
    page.fill("#rewrite", text)
    page.wait_for_function("!document.querySelector('#remarks').innerText.includes('from 18 to 36')")
    assert page.inner_text("#verdict").startswith("Everything is still there")
    assert len(page.sent) == before
    assert page.problems == []
