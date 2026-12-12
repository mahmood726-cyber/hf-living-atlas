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
home = tmp / "Downloads" / zip_path.stem
zipfile.ZipFile(zip_path).extractall(home)
zipfile.ZipFile(zip_path).extractall(tmp / "Elsewhere")  # pictures cannot be found from here
pages = sorted(f for f in home.glob("*-bias.html") if not f.name.startswith("START"))
assert len(pages) == 20, len(pages)
for name in ["START-RISK-OF-BIAS.html", "UNDERSTAND-ROB.html", "rob2/rob2-cribsheet.pdf", *[f"rob2/algorithm-d{n}.jpg" for n in range(1, 6)]]:
    assert (home / name).is_file(), name


def open_as(pg, path, name):
    pg.goto(path.as_uri())
    pg.fill("#name", name)
    pg.click("#start")


def answer(pg, q, value):
    pg.click(f"#card-{q} .ans button:text-is('{value}')")


def click_highlight(pg):
    hit = pg.locator(".hl[data-hit='0']").first  # the first place listed on the question
    hit.evaluate("n => n.scrollIntoView({block: 'center'})")
    pg.wait_for_timeout(100)
    b = hit.bounding_box()
    pg.mouse.click(b["x"] + min(40, b["width"] / 2), b["y"] + b["height"] / 2)


def save(pg, name):
    with pg.expect_download() as d:
        pg.click("#save")
    d.value.save_as(tmp / name)
    return tmp / name


with sync_playwright() as p:
    br = p.chromium.launch()
    ctx = br.new_context(viewport={"width": 1366, "height": 660}, accept_downloads=True)
    pg = ctx.new_page()
    errors = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    thin = []
    for path in pages:
        open_as(pg, path, "Empty Check")
        pg.wait_for_selector("#pg0 img")
        pg.wait_for_function("() => { const i = document.querySelector('#pg0 img'); return i.complete && i.naturalWidth > 0; }")
        assert not pg.inner_text("#warn"), (path.name, pg.inner_text("#warn"))
        assert pg.locator(".ans button.sel, .ev").count() == 0, path.name
        assert pg.inner_text("#prog").startswith("0 of 7"), path.name
        with_hits = pg.evaluate("Object.values(D.hits).filter(h => h.length).length")
        assert with_hits >= 8, (path.name, with_hits)
        if pg.locator(".hl").count() == 0:
            thin.append(path.name)
    assert len(thin) <= 2, thin

    path = home / "CONFIRM-HF-bias.html"
    open_as(pg, path, "Ann Tester")
    pg.wait_for_timeout(300)
    assert pg.locator(".card.on").count() == 1 and pg.locator(".hl").count() > 0
    assert pg.locator("#line path").count() >= 1, "no yellow line from the question to the paper"
    assert pg.locator("#card-q1_1 .yn").is_visible()
    answer(pg, "q1_1", "Yes")
    click_highlight(pg)
    assert pg.locator(".ev").count() == 1 and "random" in pg.inner_text("#card-q1_1 .quote").lower()
    assert pg.locator("#line path[stroke='#13733b']").count() == 1
    pg.click("#tabs button:has-text('2 Sticking')")
    assert "off" in pg.get_attribute("#card-q2_3", "class")
    answer(pg, "q2_1", "Yes")
    assert "off" not in pg.get_attribute("#card-q2_3", "class")
    answer(pg, "q2_1", "No")
    answer(pg, "q2_2", "No")
    assert "Not needed" in pg.inner_text("#card-q2_3")
    pg.click("#tabs button:has-text('1 Random')")
    pg.click(".judge button:text-is('Low risk')")
    assert pg.locator("#tabs .dot.g").count() == 1 and pg.inner_text("#prog").startswith("1 of 7")
    pg.wait_for_function("() => [...document.querySelectorAll('details img')].every(i => true)")
    pg.click("#tabs button:has-text('3 Missing')")
    assert pg.locator(".card[id^=card-]").count() == 0, "questions shown before saying the outcome is reported"
    pg.click("#st-reported")
    answer(pg, "q3_1", "Probably yes")
    pg.click("#groups button:has-text('Exercise')")
    pg.click("#st-not")
    assert pg.inner_text("#prog").startswith("1 of 6")
    a = save(pg, "a.csv")
    assert "judgement(s) still empty" in pg.inner_text("#warn")
    head, *rows = a.read_text(encoding="utf-8-sig").splitlines()
    assert head.endswith('"quote"')
    assert any('"q1_1"' in r and '"Yes"' in r and "andom" in r for r in rows), rows[:3]
    assert any('"q2_3"' in r and '"Not applicable"' in r for r in rows)
    assert any('"exercise"' in r and '"not reported"' in r for r in rows)
    pg.reload()
    pg.fill("#name", "Ann Tester")
    pg.click("#start")
    assert pg.locator("#card-q1_1 .ans button.sel").inner_text() == "Yes" and pg.locator(".ev").count() == 1

    # the saved file restores the work in a fresh browser
    fresh = br.new_context(viewport={"width": 1366, "height": 660}, accept_downloads=True).new_page()
    fresh.on("pageerror", lambda e: errors.append(str(e)))
    open_as(fresh, path, "ann tester")
    fresh.set_input_files("#load", str(a))
    fresh.wait_for_selector("#card-q1_1 .ans button.sel")
    assert fresh.locator(".ev").count() == 1 and fresh.locator(".judge button.sel").inner_text() == "Low risk"
    again = save(fresh, "again.csv").read_text(encoding="utf-8-sig").lower()
    assert again == a.read_text(encoding="utf-8-sig").lower(), "restore then save changed the file"

    open_as(pg, path, "Ben Other")
    assert pg.locator(".ans button.sel, .ev").count() == 0
    answer(pg, "q1_1", "No")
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
    assert pg.locator(".page").count() == pg.evaluate("D.pages.length") and pg.locator(".hl").count() > 0

    pg.goto((home / "UNDERSTAND-ROB.html").as_uri())
    assert pg.locator("#practice .card").count() == 8 and pg.locator("svg image").count() == 1
    pg.click("#practice .card >> nth=0 >> button:text-is('No')")
    assert "1 of 1 right" in pg.inner_text("#score") and "Right." in pg.inner_text("#practice .card >> nth=0 >> .why")
    assert not errors, errors
    br.close()

r = subprocess.run([sys.executable, str(ROOT / "scripts" / "reconcile_extraction.py"), str(a), str(b), "--out", str(tmp / "rec")], capture_output=True, text=True)
assert r.returncode == 0, r.stderr
assert "q1_1" in (tmp / "rec" / "disagreements.csv").read_text(encoding="utf-8-sig")
print("PASS: 20 risk-of-bias pages open blank with pictures and highlights; lines, evidence click, follow-up questions, judgements, "
      "reload, restore, isolation, part-zip picker, lesson and comparison work" + (f"; no highlight on first question: {thin}" if thin else ""))
