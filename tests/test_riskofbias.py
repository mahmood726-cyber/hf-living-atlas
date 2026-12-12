"""Browser test of the risk-of-bias pages, run the way a recipient would use them.

    python tests/test_riskofbias.py ROB_ZIP EMAIL_PARTS_DIR
"""
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
zip_path, parts = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
# lay the files out as Windows "Extract all" leaves them: each zip in a folder of its own name, side by side
tmp = Path(tempfile.mkdtemp())
for z in sorted(parts.glob("*.zip")):
    zipfile.ZipFile(z).extractall(tmp / "Downloads" / z.stem)
zipfile.ZipFile(zip_path).extractall(tmp / "Downloads" / zip_path.stem)
zipfile.ZipFile(zip_path).extractall(tmp / "Elsewhere")  # pictures cannot be found from here
pages = sorted(f for f in (tmp / "Downloads" / zip_path.stem).glob("*-bias.html") if not f.name.startswith("START"))
assert len(pages) == 20, len(pages)


def open_as(pg, path, name):
    pg.goto(path.as_uri())
    pg.fill("#name", name)
    pg.click("#start")


def save(pg, name):
    with pg.expect_download() as d:
        pg.click("#save")
    d.value.save_as(tmp / name)
    return tmp / name


def mark(pg, selector, value):
    pg.locator(selector).focus()
    pg.select_option(selector, value)
    n, w = pg.evaluate("() => [0, D.pages[0].words[40]]")
    pg.evaluate("([y]) => { const p = document.getElementById('pg0'); document.getElementById('pages').scrollTop = y * p.offsetHeight - 200; }", [w[1]])
    box = pg.locator("#pg0").bounding_box()
    pg.mouse.click(box["x"] + (w[0] + w[2]) / 2 * box["width"], box["y"] + (w[1] + w[3]) / 2 * box["height"])


with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": 1366, "height": 660}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    for path in pages:
        open_as(pg, path, "Empty Check")
        pg.wait_for_selector("#pg0 img")
        pg.wait_for_function("() => { const i = document.querySelector('#pg0 img'); return i.complete && i.naturalWidth > 0; }")
        assert not pg.inner_text("#warn"), (path.name, pg.inner_text("#warn"))
        assert pg.evaluate("[...document.querySelectorAll('#right select, #right textarea')].every(i => !i.value)"), path.name
    path = next(x for x in pages if x.name == "CONFIRM-HF-bias.html")
    open_as(pg, path, "Ann Tester")
    first = "#b-d1 select >> nth=0"
    first_id = pg.locator(first).get_attribute("id")
    mark(pg, f"[id='{first_id}']", "Yes")
    assert pg.input_value(first) == "Yes" and pg.locator(".ring.on").count() == 1
    assert pg.get_attribute("#path", "d").startswith("M"), "no yellow line"
    pg.check("#b-death input[value=reported]")
    pg.select_option("#b-death select >> nth=0", "No")
    pg.check("#b-exercise input[value='not reported']")
    a = save(pg, "a.csv")
    assert "judgement(s) still empty" in pg.inner_text("#warn")
    head, *rows = a.read_text(encoding="utf-8-sig").splitlines()
    assert head.endswith('"quote"') and any('"q1_1"' in r and '"Yes"' in r and not r.endswith(',""') for r in rows), rows[:3]
    pg.reload()
    pg.fill("#name", "Ann Tester")
    pg.click("#start")
    assert pg.input_value(first) == "Yes" and pg.locator(".ring").count() == 1
    open_as(pg, path, "Ben Other")
    assert pg.input_value(first) == ""
    pg.select_option(first, "No")
    b = save(pg, "b.csv")
    # unzipped somewhere else: the reader picks the zip, nothing is moved
    lone = tmp / "Elsewhere" / "CONFIRM-HF-bias.html"
    open_as(pg, lone, "Cat Third")
    pg.wait_for_selector("#needzip")
    part = pg.evaluate("D.part")
    wrong = next(z for z in parts.glob("*.zip") if f"part{part}of" not in z.name)
    pg.set_input_files("#zipfile", str(wrong))
    pg.wait_for_function("() => document.querySelector('#needzip').textContent.includes('does not hold')")
    pg.set_input_files("#zipfile", str(next(parts.glob(f"*part{part}of*.zip"))))
    pg.wait_for_selector("#pg0 img")
    pg.wait_for_function("() => [...document.querySelectorAll('.page img')].slice(0, 2).every(i => i.complete && i.naturalWidth > 0)")
    assert pg.locator(".page").count() == pg.evaluate("D.pages.length")
    mark(pg, f"[id='{first_id}']", "Yes")
    assert pg.locator(".ring.on").count() == 1
    assert not errors, errors
    br.close()

r = subprocess.run([sys.executable, str(ROOT / "scripts" / "reconcile_extraction.py"), str(a), str(b), "--out", str(tmp / "rec")], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
assert "q1_1" in (tmp / "rec" / "disagreements.csv").read_text(encoding="utf-8-sig")
print("PASS: 20 risk-of-bias pages find their pictures with nothing moved, or from the part zip, and start blank; answer, ring, line, quote, reload, isolation and comparison work")
