"""Checks on the screening pack and page behaviour. Run: python tests/test_screening.py PACK_DIR"""
import csv
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "reviews" / "HF-14-iv-iron" / "search" / "run-v1.1-2026-12-12"


def check_reconcile():
    """Two invented readers over every record, one disagreement, then a third person settles it."""
    cols = "batch,record_id,source,decision,reason,note,reviewer,role,time_utc,seconds".split(",")
    ids = [(i, "PubMed", "batch01") for i in (RUN / "pmids.txt").read_text().split()]
    ids += [(i, "ClinicalTrials.gov", "registry") for i in (RUN / "nct_ids.txt").read_text().split()]
    with tempfile.TemporaryDirectory() as d:
        def save(name, rows, encoding="utf-8"):
            path = Path(d) / name
            with path.open("w", encoding=encoding, newline="") as f:
                w = csv.writer(f)
                w.writerow(cols)
                w.writerows(rows)
            return str(path)

        def row(rec, decision, who, role="first"):
            return [rec[2], rec[0], rec[1], decision, "", "", who, role, "2026-12-13T00:00:00Z", 5]

        def run(*files):
            r = subprocess.run([sys.executable, str(ROOT / "scripts" / "reconcile.py"), *files, "--out", d], capture_output=True, text=True)
            return r.returncode, r.stdout + r.stderr

        a = save("a.csv", [row(r, "include" if k < 3 else "exclude", "Ann") for k, r in enumerate(ids)], "utf-8-sig")
        b = save("b.csv", [row(r, "include" if k < 2 else "exclude", "Ben") for k, r in enumerate(ids)])
        code, text = run(a, b)
        assert code != 0 and "NOT COMPLETE" in text and not (Path(d) / "fulltext.csv").exists(), text
        third = save("c.csv", [row(ids[2], "unsure", "Cat", "second")])
        code, text = run(a, b, third)
        assert code == 0, text
        assert len((Path(d) / "fulltext.csv").read_text().splitlines()) == 4, "full-text list wrong"
        code, text = run(a, save("bad.csv", [row(ids[0], "Exclude", "Ben")]))
        assert code != 0 and "not valid" in text, text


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
        pg = b.new_context(viewport={"width": 1366, "height": 660}).new_page()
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
        for k, key in enumerate(("i", "2", "i", "4", "i", "u", "u", "1", "3")):
            pg.wait_for_timeout(350)
            pg.keyboard.press(key)
            assert pg.inner_text("#feedback").startswith("Correct."), (k, pg.inner_text("#feedback"))
            if pg.is_enabled("#next"):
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
        assert "Too fast" in pg.inner_text("#state")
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

        # the first click after typing a name counts
        pg.goto((pack / "batch01.html").resolve().as_uri())
        pg.fill("#who", "Quick")
        pg.click(".big [data-d=include]")
        assert "1 answered" in pg.inner_text("#count"), "first click after typing the name was ignored"
        pg.evaluate("localStorage.clear()")

        # data safety: space after a click, a note typed late, going away and back, a second tab
        pg.goto((pack / "batch01.html").resolve().as_uri())
        pg.fill("#who", "Safety")
        pg.press("#who", "Enter")
        pg.wait_for_timeout(350)
        pg.click(".big [data-d=include]")
        pg.wait_for_timeout(350)
        pg.keyboard.press("Space")
        pg.keyboard.press("Enter")
        assert "1 answered" in pg.inner_text("#count"), "space or enter answered a record after a click"
        pg.click("#prev")
        pg.fill("#note", "late note")
        pg.press("#note", "Enter")
        pg.click("#next")
        pg.click("#prev")
        assert pg.input_value("#note") == "late note", "note lost"
        pg.goto((pack / "START-HERE.html").resolve().as_uri())
        pg.go_back()
        assert "1 answered" in pg.inner_text("#count"), "answers missing after Back"
        other = pg.context.new_page()
        other.goto((pack / "batch01.html").resolve().as_uri())
        for tab, k in ((pg, 1), (other, 2), (pg, 3)):  # the second tab was opened before these answers
            tab.bring_to_front()
            tab.evaluate("k=>{i=k;show()}", k)
            tab.wait_for_timeout(350)
            tab.keyboard.press("u")
        kept = pg.evaluate("Object.keys(JSON.parse(localStorage.getItem(key()))).length")
        assert kept == 4, ("two tabs lost answers", kept)
        pg.evaluate("localStorage.clear()")
        assert not errors, errors
        b.close()
    check_reconcile()
    print(f"PASS: {len(seen)} records each once; {lines} lines over {records} first screens; rules, buttons, practice, keys, "
          "reload, export, second-reader mode, data-safety cases and merging two readers work")


if __name__ == "__main__":
    main(sys.argv[1])
