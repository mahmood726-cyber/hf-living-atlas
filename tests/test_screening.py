"""Checks on the screening pack and page behaviour. Run: python tests/test_screening.py PACK_DIR"""
import csv
import json
import re
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "reviews" / "HF-14-iv-iron" / "search" / "run-v1.1-2026-12-12"


def main(pack):
    pack = Path(pack)
    expected = set((RUN / "pmids.txt").read_text().split()) | set((RUN / "nct_ids.txt").read_text().split())
    seen = []
    for f in sorted(pack.glob("batch*.html")) + [pack / "registry.html"]:
        data = json.loads(re.search(r"ALL=(\[.*?\]), RULES=", f.read_text(encoding="utf-8"), re.S).group(1))
        seen += [r["id"] for r in data]
        assert all("answer" not in r and r["title"] for r in data)
    assert len(seen) == len(set(seen)) and set(seen) == expected, (len(seen), len(expected))

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1366, "height": 660})
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))

        # every real record: rules shown, the buttons reachable, and a line wherever a marked word is on screen
        lines, records = 0, 0
        for name in ("batch01", "registry"):
            pg.goto((pack / f"{name}.html").resolve().as_uri())
            n, bad = pg.evaluate("""()=>{const bad=[];let n=0;for(i=0;i<list.length;i++){show();
                const paths=document.querySelectorAll('#lines path').length;n+=paths;
                if(document.querySelectorAll('.rule').length!==5)bad.push([list[i].id,'rules']);
                if(document.querySelector('.big').getBoundingClientRect().bottom>innerHeight)bad.push([list[i].id,'buttons']);
                const visible=[...document.querySelectorAll('#rec h1 mark')].length;
                if(visible&&!paths)bad.push([list[i].id,'no line']);}
                return [n,bad.slice(0,5)]}""")
            assert not bad, bad
            lines += n
            records += pg.evaluate("list.length")

        # practice: each invented record gives the stated answer as correct
        pg.goto((pack / "practice.html").resolve().as_uri())
        for k, key in enumerate(("i", "2", "i", "4", "i", "u", "u")):
            pg.wait_for_timeout(350)
            pg.keyboard.press(key)
            assert pg.inner_text("#feedback").startswith("Correct."), (k, pg.inner_text("#feedback"))
            pg.click("#next")

        # warning words: background mentions must not turn a rule red; real ones must
        pg.goto((pack / "batch01.html").resolve().as_uri())
        card = "([id,n])=>{i=list.findIndex(r=>r.id===id);show();return document.querySelector('#rule'+n).className}"
        for rid, rule, red in (("40582343", 4, False), ("34162484", 1, False), ("33784968", 1, True), ("28510680", 2, True)):
            cls = pg.evaluate(card, [rid, rule])
            assert ("has-warn" in cls) == red, (rid, rule, cls)

        pg.goto((pack / "batch01.html").resolve().as_uri())
        pg.fill("#who", "Test Reader")
        pg.press("#who", "Enter")
        pg.wait_for_timeout(350)
        pg.keyboard.press("i")
        pg.keyboard.press("i")  # an immediate second press must not answer the next record
        assert "1 answered" in pg.inner_text("#count"), "a double press recorded two answers"
        pg.wait_for_timeout(350)
        pg.keyboard.press("4")
        pg.keyboard.press("z")
        assert "1 answered" in pg.inner_text("#count"), "undo did not remove the last answer"
        for key in ("u", "2"):
            pg.wait_for_timeout(350)
            pg.keyboard.press(key)
        pg.fill("#note", "=1+1")
        pg.wait_for_timeout(350)
        pg.click(".big [data-d=include]")
        pg.reload()
        pg.fill("#who", "Test Reader")
        pg.press("#who", "Tab")
        assert "4 answered" in pg.inner_text("#count"), "answers did not survive a reload"
        with pg.expect_download() as d:
            pg.click("#export")
        out = pack / "_test.csv"
        d.value.save_as(out)
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        assert [r["decision"] for r in rows] == ["include", "unsure", "exclude", "include"], rows
        assert rows[2]["reason"] == "no intravenous iron" and rows[3]["note"] == "'=1+1"
        pg.click("#more summary")
        pg.select_option("#role", "second")
        pg.set_input_files("#first", str(out))
        pg.wait_for_function("document.querySelector('#count').innerText.startsWith('Record 1 of 4')")
        assert pg.inner_text("#state") == "Not answered yet", "second reader can see the first reader's answer"
        pg.evaluate("localStorage.clear()")
        out.unlink()
        assert not errors, errors
        b.close()
    print(f"PASS: {len(seen)} records each once; {lines} lines over {records} first screens; rules, buttons, practice, keys, "
          "reload, export and second-reader mode work")


if __name__ == "__main__":
    main(sys.argv[1])
