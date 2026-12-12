"""Browser test of the extraction pages.

    python tests/test_extraction.py OUT_DIR [SHOT.png]
"""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
out = Path(sys.argv[1]).resolve()
built = json.loads((out / "build.json").read_text(encoding="utf-8"))["built"]
tmp = Path(tempfile.mkdtemp())


def open_as(pg, slug, name):
    pg.goto((out / f"{slug}.html").as_uri())
    pg.fill("#name", name)
    pg.click("#start")


def click_word(pg, pred):
    """Scroll to and click the first word satisfying pred; returns (page index, word)."""
    hit = pg.evaluate("""(src) => { const pred = eval(src);
        for (let n = 0; n < D.pages.length; n++) for (const w of D.pages[n].words) if (pred(w[4])) return [n, w]; return null; }""", pred)
    assert hit, pred
    n, w = hit
    pg.evaluate("([n, y]) => { const p = document.getElementById('pg' + n); document.getElementById('pages').scrollTop = p.offsetTop - document.getElementById('pages').offsetTop + y * p.offsetHeight - 250; }", [n, w[1]])
    box = pg.locator(f"#pg{n}").bounding_box()
    pg.mouse.click(box["x"] + (w[0] + w[2]) / 2 * box["width"], box["y"] + (w[1] + w[3]) / 2 * box["height"])
    return n, w


def save(pg, name):
    with pg.expect_download() as d:
        pg.click("#save")
    path = tmp / name
    d.value.save_as(path)
    return path


with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": 1366, "height": 660}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))

    # every page opens, shows its pictures and starts with every box empty
    for _, slug, npages, _ in built:
        open_as(pg, slug, "Empty Check")
        pg.wait_for_function("() => { const i = document.querySelector('#pg0 img'); return i.complete && i.naturalWidth > 0; }")
        assert pg.locator(".page").count() == npages, slug
        missing = [s for s in pg.evaluate("D.pages.map(p => p.src)") if not (out / s).exists()]
        assert not missing, (slug, missing[:3])
        assert pg.evaluate("[...document.querySelectorAll('#right input[type=text], #right textarea, #right select:not([id^=t-])')].every(i => !i.value)"), slug
        assert pg.locator(".ring").count() == 0, slug

    slug = built[0][1]
    open_as(pg, slug, "Ann Tester")
    first = "#b-baseline input >> nth=0"
    pg.click(first)
    assert pg.locator("#pagebar button.hint").count() > 0, "no pages suggested for the baseline table"
    n, w = click_word(pg, r"(t) => /^\d{2,4}$/.test(t)")
    assert pg.input_value(first) == w[4], (pg.input_value(first), w[4])
    assert pg.locator(".ring.on").count() == 1
    d = pg.get_attribute("#path", "d")
    assert d and d.startswith("M"), "no yellow line from the ring to the box"
    assert f"p{n + 1}" in pg.locator("#b-baseline .src").first.inner_text()
    # a box that already has text is not overwritten by a click
    pg.fill(first, "150")
    click_word(pg, r"(t) => /^\d{2,4}$/.test(t)")
    assert pg.input_value(first) == "150"

    # outcome: must say reported or not before boxes appear
    assert pg.locator("#b-acm input[type=text]").count() == 0
    pg.check("#b-acm input[value=reported]")
    pg.select_option("#b-acm .inst select >> nth=1", "hazard ratio")
    pg.fill("#b-acm input[type=text] >> nth=0", "0.91")
    pg.fill("#b-acm input[type=text] >> nth=1", "-0.5")
    pg.click("#b-acm button:has-text('another time point')")
    assert pg.locator("#b-acm .inst").count() == 2
    assert pg.locator("#b-acm input[type=text] >> nth=0").input_value() == "0.91"
    # 'not reported' is refused while values are present
    pg.check("#b-acm input[value=reported]")
    pg.click("#b-acm input[value='not reported']")
    assert pg.evaluate("S.status.acm") == "reported"
    assert pg.is_checked("#b-acm input[value=reported]")
    pg.check("#b-sae input[value='not reported']")
    pg.fill("#b-acm textarea", '=HYPERLINK("x")')

    # reload keeps everything, including the ring
    pg.reload()
    pg.fill("#name", "  ann   tester ")
    pg.click("#start")
    assert pg.input_value(first) == "150"
    assert pg.locator("#b-acm input[type=text] >> nth=0").input_value() == "0.91"
    assert pg.locator(".ring").count() == 1
    a_file = save(pg, "a.csv")
    text = a_file.read_text(encoding="utf-8-sig")
    assert '"\'=HYPERLINK(""x"")"' in text, "formula not neutralised"
    assert '"-0.5"' in text

    # someone else in the same browser starts empty
    open_as(pg, slug, "Ben Other")
    assert pg.input_value(first) == "" and pg.locator(".ring").count() == 0
    pg.fill(first, "151")
    pg.check("#b-acm input[value=reported]")
    pg.fill("#b-acm input[type=text] >> nth=0", ".910")
    b_file = save(pg, "b.csv")

    # restore from a saved file in a clean browser
    ctx2 = br.new_context(viewport={"width": 1366, "height": 660}, accept_downloads=True)
    pg2 = ctx2.new_page()
    pg2.on("pageerror", lambda e: errors.append(str(e)))
    open_as(pg2, slug, "Ann Tester")
    pg2.set_input_files("#load", str(a_file))
    pg2.wait_for_function("() => Object.keys(S.cells).length > 0")
    assert pg2.input_value(first) == "150" and pg2.locator(".ring").count() == 1
    assert save(pg2, "a2.csv").read_text(encoding="utf-8-sig").lower() == text.lower(), "restored file differs from the saved one"

    if len(sys.argv) > 2:
        open_as(pg, slug, "Example Person")
        pg.click(first)
        click_word(pg, r"(t) => /^\d{2,4}$/.test(t)")
        pg.screenshot(path=sys.argv[2])
    assert not errors, errors
    br.close()


def reconcile(*files):
    return subprocess.run([sys.executable, str(ROOT / "scripts" / "reconcile_extraction.py"), *map(str, files), "--out", str(tmp / "rec")],
                          capture_output=True, text=True)


r = reconcile(a_file, b_file)
assert r.returncode == 0, r.stderr
dis = (tmp / "rec" / "disagreements.csv").read_text(encoding="utf-8-sig")
assert "150" in dis and "151" in dis
agreed = (tmp / "rec" / "agreed.csv").read_text(encoding="utf-8-sig")
assert ",acm,12 months,est,0.91," in agreed, "0.91 and .910 should count as the same number"
r = reconcile(a_file, tmp / "a2.csv")
assert r.returncode != 0 and "same person" in r.stderr
print(f"PASS: {len(built)} trial pages open blank with their pictures; click-to-fill, ring, yellow line, reload, "
      "saved-file restore, second person isolated, and the two-person comparison work")
