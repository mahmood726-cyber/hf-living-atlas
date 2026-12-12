"""Browser test of the one-result-per-screen checking page.

    python tests/test_check.py PAGE.html
"""
import json
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

page_file = Path(sys.argv[1]).resolve()
tmp = Path(tempfile.mkdtemp())


def ready(pg):
    pg.wait_for_function("() => { const b = document.getElementById('approve'); return b && !b.classList.contains('wait'); }")


with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": 1366, "height": 660}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(page_file.as_uri())
    pg.locator("#who").press_sequentially("Ann Tester")
    pg.press("#who", "Enter")  # one press must start
    assert pg.evaluate("view.name") == "card"
    total = pg.evaluate("DATA.rows.length")
    # every card shows its picture, and one box per recorded number
    for i in range(total):
        pg.evaluate(f"go('card', {i})")
        ready(pg)
        marks = pg.evaluate("ROW.get(ORDER[view.at]).shots[0].marks.length")
        assert pg.locator("#compare .col").count() == marks, i
        assert pg.evaluate("() => { const i = document.querySelector('#stage img'); return i.naturalWidth > 0; }"), i
        if marks:
            pg.wait_for_selector("#stage .ll svg path", state="attached")
    # a number changed on purpose cannot be approved
    planted = pg.evaluate("[...planted.keys()]")
    assert planted, "no number was changed on purpose"
    at = pg.evaluate("id => ORDER.indexOf(id)", planted[0])
    pg.evaluate(f"go('card', {at})")
    ready(pg)
    shown = pg.inner_text("#compare")
    pg.keyboard.press(" ")
    assert "deliberately changed" in pg.inner_text("#msg") and not pg.evaluate("done(ORDER[view.at])")
    pg.keyboard.press("x")
    ready(pg)
    assert "Found it" in pg.inner_text("#msg") and pg.inner_text("#compare") != shown
    pg.keyboard.press(" ")
    assert pg.evaluate("id => me().items[id].answer", planted[0]) == "signed off"
    # Space approves, X asks what is wrong
    first = 0 if at != 0 else 1
    pg.evaluate(f"go('card', {first})")
    ready(pg)
    pg.keyboard.press(" ")
    assert pg.evaluate(f"me().items[ORDER[{first}]].answer") == "signed off"
    second = next(i for i in range(total) if i not in (at, first))
    pg.evaluate(f"go('card', {second})")
    ready(pg)
    pg.keyboard.press("x")
    pg.fill("#other", "page says 99")
    pg.press("#other", "Enter")
    assert pg.evaluate(f"me().items[ORDER[{second}]].note") == "page says 99"
    with pg.expect_download() as d:
        pg.click("#export")
    d.value.save_as(tmp / "a.json")
    got = json.loads((tmp / "a.json").read_text(encoding="utf-8"))
    assert got["kind"] == "hf14-check" and got["reviewer"] == "Ann Tester" and len(got["signoffs"]) == 3
    assert all(s["values"] is not None for s in got["signoffs"]) and got["session"]["planted_met"] == 1
    pg.reload()
    assert "3 of" in pg.inner_text("#where")
    pg.locator("#who").fill("Ben Other")
    pg.click("#begin")  # one click must start
    assert pg.evaluate("view.name") == "card"
    assert "0 of" in pg.inner_text("#where")
    assert not errors, errors
    br.close()
print(f"PASS: {total} cards show their picture, boxes and lines; approve, flag, changed-number guard, save and reload work")
