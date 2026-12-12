"""Build blank RoB 2 pages that reuse the page pictures of the extraction pack.

    python scripts/build_riskofbias.py PACK_DIR EMAIL_PARTS_DIR CRIBSHEET.pdf OUT_DIR

Each question highlights sentences worth reading (found by word matching) and joins them to the
question with lines. No answer is pre-filled and no judgement is calculated.
RoB 2 cribsheet, 22 August 2019, Higgins, Savovic, Page and Sterne, CC BY-NC-ND 4.0,
https://www.riskofbias.info : shipped unaltered beside the pages, never stored in this repository.
"""
import base64
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

import pymupdf
from playwright.sync_api import sync_playwright

from riskofbias_help import CONDITIONS, DOMAINS, GROUPS, STRONG, Q

HERE = Path(__file__).parent
VERSION = "rob2"
# a reference-list entry: a run of authors, or journal year;volume
CITATION = re.compile(r"(?:[A-Z][A-Za-z'-]+ [A-Z]{1,3}, ){2}|\b(?:19|20)\d\d;\s?\d+\s?[:(]|\bdoi:")


def pack_data(path):
    text = path.read_text(encoding="utf-8")
    start = text.index("const D = ") + len("const D = ")
    return json.JSONDecoder().raw_decode(text, start)[0]


def sentences(words):
    """Group a page's words (reading order) into sentences, breaking at full stops and big jumps."""
    out, run = [], []
    for w in words:
        if run:
            last = run[-1]
            new_line = abs(w[1] - last[1]) > .004
            jump = w[1] - last[1] > .03 or last[1] - w[1] > .03 or (not new_line and w[0] - last[2] > .04)
            if jump:
                out.append(run)
                run = []
        run.append(w)
        if re.search(r"[a-z\)\]0-9%]{2}[.?!]\d{0,2}(?:,\d+)*$", w[4]):
            out.append(run)
            run = []
    if run:
        out.append(run)
    return out


def rects(run):
    """One rectangle per printed line of a sentence."""
    lines = []
    for w in run:
        if lines and abs(w[1] - lines[-1][1]) < .006 and w[0] - lines[-1][2] < .05:
            r = lines[-1]
            lines[-1] = [min(r[0], w[0]), min(r[1], w[1]), max(r[2], w[2]), max(r[3], w[3])]
        else:
            lines.append(w[:4])
    return [[round(v, 4) for v in r] for r in lines]


def find_hits(pages):
    """For each question, the sentences that use its words. Reference lists are skipped."""
    found = {q: [] for q in Q}
    in_references = {}
    for n, p in enumerate(pages):
        runs = sentences(p["words"])
        listed = [i for i, run in enumerate(runs) if CITATION.search(" ".join(w[4] for w in run))]
        if len(listed) >= 6:  # a page of references: stop where the list starts
            runs = runs[:listed[0]]
        for run in runs:
            text = " ".join(w[4] for w in run)
            text = re.sub(r"(\w)- (\w)", r"\1\2", text)  # words split over two lines
            if re.match(r"(?i)\s*references\b", text) and len(text) < 120:
                in_references[p["doc"]] = True
            if in_references.get(p["doc"]) or not 25 <= len(text) <= 600:
                continue
            if CITATION.search(text):
                continue
            groups = [g["id"] for g in GROUPS if re.search(g["words"], text, re.I)]
            for q, (*_, pattern) in Q.items():
                matches = {m.group(0).lower() for m in re.finditer(pattern, text, re.I)}
                if matches:
                    strong = 1 if q in STRONG and re.search(STRONG[q], text, re.I) else 0
                    found[q].append((len(matches) + 10 * strong, n, {"p": n, "r": rects(run)[:8], "q": text[:300], "g": groups, "s": strong}))
    for q, items in found.items():
        # main paper before supplement, more distinct terms first, then reading order
        items.sort(key=lambda x: (pages[x[1]]["doc"] != "paper", -x[0], x[1]))
        best = items[:12]
        for g in GROUPS:  # keep a few that name each outcome group
            extra = [x for x in items[12:] if g["id"] in x[2]["g"]][:3]
            best += [x for x in extra if x not in best]
        found[q] = [x[2] for x in best]
    return found


def cribsheet_files(crib, folder):
    """The unaltered cribsheet, pictures of its five decision diagrams, and each domain's first page."""
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy2(crib, folder / "rob2-cribsheet.pdf")
    doc = pymupdf.open(crib)
    first, diagram = {}, {}
    for i, page in enumerate(doc):
        text = " ".join(page.get_text().split())
        for n in range(1, 6):
            if f"Domain {n}:" in text and n not in first and (n != 2 or "assignment" in text):
                first[n] = i + 1
        if "Algorithm for suggested judgement" in text:
            current = max((n for n, p in first.items() if p <= i + 1), default=None)
            if current and current not in diagram:
                diagram[current] = i
    if sorted(first) != [1, 2, 3, 4, 5] or sorted(diagram) != [1, 2, 3, 4, 5]:
        sys.exit(f"STOP: the cribsheet is not laid out as expected (domains {sorted(first)}, diagrams {sorted(diagram)}).")
    for n, i in diagram.items():
        doc[i].get_pixmap(dpi=110).save(folder / f"algorithm-d{n}.jpg", jpg_quality=80)
    return first


def lesson(pack, out, made):
    """The lesson page, with a labelled screenshot of a working page."""
    slug = next(m[2] for m in made if m[1] == "CONFIRM-HF")
    page_html = (HERE / "riskofbias_lesson.html").read_text(encoding="utf-8")
    example = out / "_example.html"
    example.write_text((out / f"{slug}-bias.html").read_text(encoding="utf-8"), encoding="utf-8")
    shutil.copytree(pack / "pages" / slug, out / "pages" / slug, dirs_exist_ok=True)  # only for the screenshot
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1366, "height": 720})
            page.goto(example.as_uri())
            page.fill("#name", "Example Person")
            page.click("#start")
            page.wait_for_selector("#pg0 img")
            page.wait_for_timeout(900)

            def around(selector):
                """The box that just holds every element matching the selector."""
                b = page.eval_on_selector_all(selector, "n => n.map(e => e.getBoundingClientRect()).map(r => [r.left, r.top, r.right, r.bottom])")
                return min(r[0] for r in b), min(r[1] for r in b), max(r[2] for r in b), max(r[3] for r in b)

            marks = [around(".hl.first"), around(".card.on .yn"), around(".card.on .places button"), around(".card.on .ans button"), around("#tabs button")]
            shot = page.screenshot()
            browser.close()
    finally:
        example.unlink()
        shutil.rmtree(out / "pages")
    labels = [("A", "Sentences worth reading are yellow, joined to the question by yellow lines. Click one to save it as your evidence."),
              ("B", "Plain-language help: when to answer Yes and when No."),
              ("C", "Jump to each place in the paper."),
              ("D", "Your answer."),
              ("E", "The five domains. A dot turns green, amber or red with your judgement.")]
    svg = ['<svg viewBox="0 0 1366 720" style="width:100%;border:1px solid #888">',
           f'<image href="data:image/png;base64,{base64.b64encode(shot).decode()}" width="1366" height="720"/>']
    for (letter, _), (x0, y0, x1, y1) in zip(labels, marks):
        bx, by = min(x1 + 20, 1348), (y0 + y1) / 2
        svg.append(f'<rect x="{x0 - 3:.0f}" y="{y0 - 3:.0f}" width="{x1 - x0 + 6:.0f}" height="{y1 - y0 + 6:.0f}" rx="6" fill="none" stroke="#d1006c" stroke-width="3"/>'
                   f'<circle cx="{bx:.0f}" cy="{by:.0f}" r="15" fill="#d1006c" stroke="#fff" stroke-width="3"/>'
                   f'<text x="{bx:.0f}" y="{by + 6:.0f}" text-anchor="middle" font-size="17" font-weight="700" fill="#fff">{letter}</text>')
    svg.append("</svg><table>" + "".join(f"<tr><td><b>{x}</b></td><td>{t}</td></tr>" for x, t in labels) + "</table>")
    (out / "UNDERSTAND-ROB.html").write_text(page_html.replace("/*SHOT*/", "".join(svg)), encoding="utf-8")


def main():
    pack, parts_dir, crib, out = (Path(a).resolve() for a in sys.argv[1:5])
    part_of = {}
    for folder in parts_dir.iterdir():
        if folder.is_dir():
            number = int(folder.name.split("part")[1].split("of")[0])
            for entry in json.loads((folder / "build.json").read_text(encoding="utf-8"))["built"]:
                part_of[entry[1]] = number
    built = json.loads((pack / "build.json").read_text(encoding="utf-8"))["built"]
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("*.html"):
        old.unlink()
    first_page = cribsheet_files(crib, out / "rob2")
    domains = [dict(d, page=first_page[d["n"]]) for d in DOMAINS]
    template = (HERE / "riskofbias_template.html").read_text(encoding="utf-8")
    finder = (HERE / "riskofbias_pictures.js").read_text(encoding="utf-8")
    end = "</script>\n</body>"
    if template.count(end) != 1:
        sys.exit("STOP: the template has changed, cannot add the picture finder.")
    template = template.replace(end, finder + end)
    made = []
    for trial, slug, *_ in built:
        data = pack_data(pack / f"{slug}.html")
        for drop in ("blocks", "times", "hints"):
            data.pop(drop, None)
        data.update(version=VERSION, part=part_of[slug], parts=max(part_of.values()), domains=domains, groups=GROUPS,
                    conditions=CONDITIONS, q={k: v[:4] for k, v in Q.items()}, hits=find_hits(data["pages"]))
        blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        (out / f"{slug}-bias.html").write_text(template.replace("/*DATA*/null", blob), encoding="utf-8")
        made.append((part_of[slug], trial, slug))
    lesson(pack, out, made)
    rows = "".join(f'<tr><td><a href="{s}-bias.html">{t}</a></td><td>pictures are in part {p}</td></tr>' for p, t, s in sorted(made))
    (out / "START-RISK-OF-BIAS.html").write_text(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Risk of bias: start here</title>
<style>body{{font:17px/1.5 Segoe UI,system-ui,sans-serif;max-width:900px;margin:0 auto;padding:16px}}table{{border-collapse:collapse}}td{{border:1px solid #bbb;padding:5px 14px}}.k{{background:#fff6bf;border-left:6px solid #f2b600;padding:8px 14px}}</style></head><body>
<h1>Intravenous iron in heart failure: risk of bias</h1>
<div class="k"><p><b>1.</b> Do the <a href="UNDERSTAND-ROB.html"><b>5-minute lesson and practice</b></a>.</p>
<p><b>2.</b> Open a trial below. Nothing has to be moved or copied; if the paper does not appear, press the button on the page and choose the zip for that part.</p>
<p><b>3.</b> Press "Save my answers" and email the file back. Work on your own, and keep these files to yourself.</p></div>
<h2>Trials</h2><table>{rows}</table>
</body></html>""", encoding="utf-8")
    target = out.parent / f"{out.name}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(out.rglob("*")):
            if p.is_file():
                z.write(p, p.relative_to(out))
    print(f"{len(made)} risk-of-bias pages; {target.name}: {target.stat().st_size / 1048576:.1f} MB")


if __name__ == "__main__":
    main()
