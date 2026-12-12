"""Checks on the screening pack and the page behaviour. Run: python tests/test_screening.py PACK_DIR"""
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
        s = f.read_text(encoding="utf-8")
        data = json.loads(re.search(r"ALL=(\[.*?\]), REASONS=", s, re.S).group(1))
        for r in data:
            seen.append(r["id"])
            assert (pack / r["img"]).stat().st_size > 2000, r["id"]
    assert len(seen) == len(set(seen)), "a record is in two batches"
    assert set(seen) == expected, (len(expected - set(seen)), len(set(seen) - expected))

    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        pg.goto((pack / "batch01.html").resolve().as_uri())
        pg.fill("#who", "Test Reader")
        pg.press("#who", "Tab")
        pg.locator("body").click(position={"x": 5, "y": 700})
        for key in ("i", "u", "2"):
            pg.keyboard.press(key)
        pg.fill("#note", "=1+1")
        pg.click("[data-d=include]")
        pg.reload()
        pg.fill("#who", "Test Reader")
        pg.press("#who", "Tab")
        assert "4 decided" in pg.inner_text("#count"), "answers did not survive a reload"
        with pg.expect_download() as d:
            pg.click("#export")
        out = pack / "_test.csv"
        d.value.save_as(out)
        rows = list(csv.DictReader(out.open(encoding="utf-8")))
        assert [r["decision"] for r in rows] == ["include", "unsure", "exclude", "include"], rows
        assert rows[2]["reason"] == "no intravenous iron" and rows[3]["note"] == "'=1+1"
        pg.select_option("#role", "second")
        pg.set_input_files("#first", str(out))
        pg.wait_for_function("document.querySelector('#count').innerText.startsWith('Record 1 of 4')")
        assert pg.inner_text("#state") == "Not decided", "second reader can see the first reader's answer"
        out.unlink()
        assert not errors, errors
        b.close()
    print(f"PASS: {len(seen)} records, each once, each with a picture; keys, reload, export and second-reader mode work")


if __name__ == "__main__":
    main(sys.argv[1])
