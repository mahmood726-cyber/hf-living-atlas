"""Build blank RoB 2 pages that reuse the page pictures of the extraction pack.

    python scripts/build_riskofbias.py PACK_DIR EMAIL_PARTS_DIR OUT_DIR

Signalling questions are from the RoB 2 cribsheet of 22 August 2019 (effect of assignment),
Higgins, Savovic, Page and Sterne, CC BY-NC-ND 4.0, https://www.riskofbias.info
Nothing is pre-filled and no judgement is calculated.
"""
import base64
import html
import json
import sys
import zipfile
from pathlib import Path

from playwright.sync_api import sync_playwright

TEMPLATE = Path(__file__).with_name("extraction_template.html")
ANS = ["Yes", "Probably yes", "Probably no", "No", "No information"]
ANS_IF = ANS + ["Not applicable"]
JUDGE = ["Low risk", "Some concerns", "High risk"]


def q(fid, label, conditional=False):
    return {"id": fid, "label": label, "choices": ANS_IF if conditional else ANS, "num": False}


def judge(fid, label="Your judgement for this domain"):
    return {"id": fid, "label": label, "choices": JUDGE, "num": False}


def facts(bid, title, fields, help_, words):
    return {"id": bid, "title": title, "kind": "facts", "timed": False, "fields": fields, "help": help_, "words": words}


D12 = [
    facts("d1", "Domain 1: the randomisation process", [
        q("q1_1", "1.1 Was the allocation sequence random?"),
        q("q1_2", "1.2 Was the allocation sequence concealed until participants were enrolled and assigned to interventions?"),
        q("q1_3", "1.3 Did baseline differences between intervention groups suggest a problem with the randomization process?"),
        judge("j1")],
        "Methods section, baseline table. Chance differences at baseline are not by themselves a problem.",
        ["randomi", "allocation", "concealed", "block", "stratif"]),
    facts("d2", "Domain 2: deviations from the intended interventions (effect of assignment)", [
        q("q2_1", "2.1 Were participants aware of their assigned intervention during the trial?"),
        q("q2_2", "2.2 Were carers and people delivering the interventions aware of participants' assigned intervention during the trial?"),
        q("q2_3", "2.3 If Y/PY/NI to 2.1 or 2.2: Were there deviations from the intended intervention that arose because of the trial context?", True),
        q("q2_4", "2.4 If Y/PY to 2.3: Were these deviations likely to have affected the outcome?", True),
        q("q2_5", "2.5 If Y/PY/NI to 2.4: Were these deviations from intended intervention balanced between groups?", True),
        q("q2_6", "2.6 Was an appropriate analysis used to estimate the effect of assignment to intervention?"),
        q("q2_7", "2.7 If N/PN/NI to 2.6: Was there potential for a substantial impact (on the result) of the failure to analyse participants in the group to which they were randomized?", True),
        judge("j2")],
        "Iron is dark: look for how participants and staff were kept unaware. Intention-to-treat, or modified intention-to-treat that only drops missing outcomes, is appropriate; per-protocol or as-treated is not.",
        ["blind", "mask", "placebo", "intention-to-treat", "modified", "per-protocol", "covid"]),
]

GROUPS = [
    ("death", "Deaths", "all-cause and cardiovascular death", ["death", "mortality", "vital status"]),
    ("hosp", "Heart failure hospitalisation", "total and first hospitalisations, and composites with cardiovascular death", ["hospitali", "adjudicat", "events committee"]),
    ("symptom", "Symptoms reported or graded", "KCCQ, other symptom scales, NYHA class", ["kccq", "nyha", "quality of life", "global assessment"]),
    ("exercise", "Exercise tests", "six-minute walk distance, peak oxygen uptake", ["6-min", "six-min", "walk", "peak vo"]),
    ("harms", "Harms", "serious adverse events, infections, low phosphate, allergic reactions, stopping treatment", ["adverse", "safety", "phosph", "hypersensitiv"]),
]


def group_block(gid, name, outcomes, words):
    return {"id": gid, "title": f"{name}: domains 3, 4, 5 and overall", "kind": "outcome", "timed": False, "words": words,
            "help": f"Covers {outcomes}. If one of these differs from the rest, say which and why in the note. "
                    "For 5.1 to 5.3 compare with the protocol, analysis plan or registry entry, and say in the note which you looked at.",
            "fields": [
                q("q3_1", "3.1 Were data for this outcome available for all, or nearly all, participants randomized?"),
                q("q3_2", "3.2 If N/PN/NI to 3.1: Is there evidence that the result was not biased by missing outcome data?", True),
                q("q3_3", "3.3 If N/PN to 3.2: Could missingness in the outcome depend on its true value?", True),
                q("q3_4", "3.4 If Y/PY/NI to 3.3: Is it likely that missingness in the outcome depended on its true value?", True),
                judge("j3", "Domain 3 judgement"),
                q("q4_1", "4.1 Was the method of measuring the outcome inappropriate?"),
                q("q4_2", "4.2 Could measurement or ascertainment of the outcome have differed between intervention groups?"),
                q("q4_3", "4.3 If N/PN/NI to 4.1 and 4.2: Were outcome assessors aware of the intervention received by study participants?", True),
                q("q4_4", "4.4 If Y/PY/NI to 4.3: Could assessment of the outcome have been influenced by knowledge of intervention received?", True),
                q("q4_5", "4.5 If Y/PY/NI to 4.4: Is it likely that assessment of the outcome was influenced by knowledge of intervention received?", True),
                judge("j4", "Domain 4 judgement"),
                q("q5_1", "5.1 Were the data that produced this result analysed in accordance with a pre-specified analysis plan that was finalized before unblinded outcome data were available for analysis?"),
                q("q5_2", "5.2 Is the numerical result being assessed likely to have been selected, on the basis of the results, from multiple eligible outcome measurements (e.g. scales, definitions, time points) within the outcome domain?"),
                q("q5_3", "5.3 Is the numerical result being assessed likely to have been selected, on the basis of the results, from multiple eligible analyses of the data?"),
                judge("j5", "Domain 5 judgement"),
                judge("overall", "OVERALL judgement for this outcome group")]}


BLOCKS = D12 + [group_block(*g) for g in GROUPS]


def swap(s, old, new):
    if s.count(old) != 1:
        sys.exit(f"STOP: the template changed, cannot find exactly once: {old[:60]}")
    return s.replace(old, new)


def make_template():
    s = TEMPLATE.read_text(encoding="utf-8")
    s = swap(s, "<b>1</b> click a box &nbsp;<b>2</b> click the number on the page &nbsp;<b>3</b> correct the box if needed",
             "<b>1</b> click an answer box &nbsp;<b>2</b> choose the answer &nbsp;<b>3</b> click the sentence in the paper that supports it")
    s = swap(s, "You extract this trial <b>on your own</b>. Another person does the same separately.",
             "You judge risk of bias for this trial <b>on your own</b>. Another person does the same separately.")
    s = swap(s, "</style>", "  .row{grid-template-columns:1fr 150px 62px;padding:3px 0;border-bottom:1px dotted #ddd}\n</style>")
    s = swap(s, '"extraction_" + D.slug', '"riskofbias_" + D.slug')
    s = swap(s, '"This paper: "', '"This trial reports these outcomes: "')
    s = swap(s, 'placeholder: "Note (not stated, unit, where else you found it, doubt)"',
             'placeholder: "Note: your reason, and anything you found outside these pages (protocol, registry)"')
    # keep the sentence that was clicked, so the other assessor can see why
    s = swap(s, "  setCell(active.id, patch);\n  srcLabel(active.id)",
             "  const mid = w ? (w[1] + w[3]) / 2 : y;\n"
             "  patch.quote = D.pages[n].words.filter(v => Math.abs((v[1] + v[3]) / 2 - mid) < .006).map(v => v[4]).join(\" \").slice(0, 300);\n"
             "  setCell(active.id, patch);\n  srcLabel(active.id)")
    s = swap(s, '"page", "x", "y"];', '"page", "x", "y", "quote"];')
    s = swap(s, 'c && c.x !== undefined ? c.x : "", c && c.y !== undefined ? c.y : ""]);',
             'c && c.x !== undefined ? c.x : "", c && c.y !== undefined ? c.y : "", c && c.quote ? c.quote : ""]);')
    s = swap(s, "if (n >= 0) { c.page = n; c.x = +r.x; c.y = +r.y; }", "if (n >= 0) { c.page = n; c.x = +r.x; c.y = +r.y; c.quote = unq(r.quote || \"\"); }")
    s = swap(s, 'if (noRing) problems.push(noRing + " value(s) have no yellow ring (fine if the note says where they came from)");',
             'if (noRing) problems.push(noRing + " answer(s) have no supporting sentence marked");\n'
             '  D.blocks.forEach(b => {\n'
             '    if (b.kind === "outcome" && S.status[b.id] !== "reported") return;\n'
             '    const open = b.fields.filter(f => f.choices.length === 3 && !cell(cellId(b.id, b.kind === "facts" ? "-" : 0, f.id)).value).length;\n'
             '    if (open) problems.push(b.title.split(":")[0] + ": " + open + " judgement(s) still empty");\n'
             '  });')
    s = swap(s, 'el("img", {src: p.src, alt: p.doc + " page " + p.page, loading: "lazy"})',
             'el("img", {src: p.src, alt: p.doc + " page " + p.page, loading: "lazy", on: {error: () => warn("The paper pictures were not found. Put this file in the folder that has START-HERE.html from part " + D.part + " of the extraction emails.")}})')
    # a domain counts as answered only once its judgements are filled in
    s = swap(s, "function blockDone(b) {\n",
             "function blockDone(b) {\n"
             "  if (b.kind === \"facts\" || S.status[b.id] === \"reported\") return b.fields.filter(f => f.choices.length === 3)\n"
             "    .every(f => cell(cellId(b.id, b.kind === \"facts\" ? \"-\" : 0, f.id)).value);\n")
    return s


def pack_data(path):
    text = path.read_text(encoding="utf-8")
    start = text.index("const D = ") + len("const D = ")
    return json.JSONDecoder().raw_decode(text, start)[0]


def main():
    pack, parts_dir, out = (Path(a).resolve() for a in sys.argv[1:4])
    part_of = {}
    for folder in parts_dir.iterdir():
        if folder.is_dir():
            number = int(folder.name.split("part")[1].split("of")[0])
            for entry in json.loads((folder / "build.json").read_text(encoding="utf-8"))["built"]:
                part_of[entry[1]] = number
    built = json.loads((pack / "build.json").read_text(encoding="utf-8"))["built"]
    template = make_template()
    out.mkdir(parents=True, exist_ok=True)
    made = []
    for trial, slug, *_ in built:
        data = pack_data(pack / f"{slug}.html")
        data.update(version="rob1", blocks=BLOCKS, part=part_of[slug])
        data["hints"] = {b["id"]: [n for n, p in enumerate(data["pages"])
                                   if any(w in " ".join(x[4] for x in p["words"]).lower() for w in b["words"])][:10] for b in BLOCKS}
        blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        page = template.replace("/*DATA*/null", blob).replace("<title>Extraction</title>", "<title>Risk of bias</title>")
        page = page.replace('document.title = "Extract: " + D.trial;', 'document.title = "Risk of bias: " + D.trial;')
        folder = out / f"for-part-{part_of[slug]}"
        folder.mkdir(exist_ok=True)
        (folder / f"{slug}-bias.html").write_text(page, encoding="utf-8")
        made.append((part_of[slug], trial, slug))
    start_page(pack, out, sorted(made))
    target = out.parent / f"{out.name}.zip"
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for p in sorted(out.rglob("*.html")):
            z.write(p, p.relative_to(out))
    print(f"{len(made)} risk-of-bias pages; {target.name}: {target.stat().st_size / 1048576:.1f} MB")


def start_page(pack, out, made):
    """One page of instructions with a labelled screenshot."""
    number, _, slug = next(m for m in made if m[1] == "CONFIRM-HF")
    example = pack / f"{slug}-bias-example.html"  # beside the pictures, only for the screenshot
    example.write_text((out / f"for-part-{number}" / f"{slug}-bias.html").read_text(encoding="utf-8"), encoding="utf-8")
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": 1366, "height": 700})
            page.goto(example.as_uri())
            page.fill("#name", "Example Person")
            page.click("#start")
            box = page.locator("#b-d1 .row select").first
            box.focus()
            n, w = page.evaluate("() => { for (let n = 0; n < D.pages.length; n++) for (const w of D.pages[n].words) "
                                 "if (/^randomi[sz]ed$/i.test(w[4]) && n === 0) return [n, w]; return [0, D.pages[0].words[60]]; }")
            page.evaluate("([n, y]) => { const q = document.getElementById('pg' + n); document.getElementById('pages').scrollTop = "
                          "q.offsetTop - document.getElementById('pages').offsetTop + y * q.offsetHeight - 300; }", [n, w[1]])
            area = page.locator(f"#pg{n}").bounding_box()
            box.select_option("Yes")
            page.mouse.click(area["x"] + (w[0] + w[2]) / 2 * area["width"], area["y"] + (w[1] + w[3]) / 2 * area["height"])
            page.wait_for_timeout(500)

            def centre(selector):
                b = page.locator(selector).first.bounding_box()
                return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

            marks = [centre(".ring.on"), centre("#b-d1 .row.on select"), centre("#b-d1 .row.on .src"), centre("#pagebar button.hint"), centre("#save")]
            shot = page.screenshot()
            browser.close()
    finally:
        example.unlink()
    labels = [("A", "The sentence you clicked. It is ringed in yellow and saved with your answer.", 0, 95),
              ("B", "Your answer. The yellow line joins it to the sentence.", -90, 70),
              ("C", "The page it came from.", -10, -70),
              ("D", "Page buttons. Yellow ones mention what this domain is about.", 250, 75),
              ("E", "Press this when you stop. It downloads your file.", 150, 0)]
    svg = ['<svg viewBox="0 0 1366 700" style="width:100%;border:1px solid #888;font:15px Segoe UI,sans-serif">',
           f'<image href="data:image/png;base64,{base64.b64encode(shot).decode()}" width="1366" height="700"/>']
    for (letter, _, dx, dy), (mx, my) in zip(labels, marks):
        bx, by = mx + dx, my + dy
        length = max((dx * dx + dy * dy) ** .5, 1)
        svg.append(f'<path d="M{bx:.0f} {by:.0f}L{mx + dx / length * 22:.0f} {my + dy / length * 22:.0f}" stroke="#f2b600" stroke-width="5"/>'
                   f'<circle cx="{bx:.0f}" cy="{by:.0f}" r="18" fill="#ffe45c" stroke="#222" stroke-width="2"/>'
                   f'<text x="{bx:.0f}" y="{by + 6:.0f}" text-anchor="middle" font-size="18" font-weight="700">{letter}</text>')
    svg.append("</svg>")
    key = "".join(f"<tr><td><b>{x}</b></td><td>{html.escape(t)}</td></tr>" for x, t, _, _ in labels)
    rows = "".join(f"<tr><td>{html.escape(t)}</td><td>part {p}</td><td>{html.escape(s)}-bias.html</td></tr>" for p, t, s in made)
    (out / "START-RISK-OF-BIAS.html").write_text(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Risk of bias: start here</title>
<style>body{{font:16px/1.5 Segoe UI,system-ui,sans-serif;max-width:1400px;margin:0 auto;padding:16px}}table{{border-collapse:collapse;margin:10px 0}}td{{border:1px solid #bbb;padding:4px 12px}}.k{{background:#fff6bf;border-left:5px solid #f2b600;padding:8px 14px;max-width:900px}}</style></head><body>
<h1>Intravenous iron in heart failure: risk of bias (RoB 2)</h1>
<div class="k">
<p><b>First, put the files in place.</b> For each folder here called <b>for-part-1</b>, <b>for-part-2</b> and so on, copy its files into the unzipped folder of that extraction part, next to its START-HERE.html. They use the same pictures of the paper.</p>
<p><b>Work on your own.</b> Two people judge every trial separately. Do not compare until both have saved.</p>
<p>Domains 1 and 2 are answered once per trial. Domains 3, 4, 5 and overall are answered for each outcome group the trial reports.</p>
<p>Before you start, read the RoB 2 guidance at <b>https://www.riskofbias.info</b>: it explains each question and suggests how answers lead to a judgement. This page does not work the judgement out for you.</p>
<p>Y = Yes, PY = Probably yes, PN = Probably no, N = No, NI = No information. Choose "Not applicable" when an "If ..." question does not apply.</p>
<p>Keep these files to yourself: they sit beside copies of journal articles.</p>
</div>
{"".join(svg)}
<table>{key}</table>
<h2>Which part each trial is in</h2><table>{rows}</table>
<p>Questions: RoB 2 cribsheet, 22 August 2019, Higgins, Savovi&#263;, Page and Sterne, licence CC BY-NC-ND 4.0.</p>
</body></html>""", encoding="utf-8")


if __name__ == "__main__":
    main()
