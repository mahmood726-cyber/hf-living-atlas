"""Build the HF-14 title/abstract screening pack: one labelled picture per record, batch pages and an instruction page.
Input: local/raw (from run_search.py). Output: local/HF14-screening/ (holds abstracts, so it is never committed).
Usage: python scripts/build_screening.py OUTPUT_DIR [--limit N]"""
import argparse
import csv
import html
import io
import json
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "local" / "raw"
BATCH = 400

RULES = [
    ("HF", r"heart failure|cardiac failure|HFrEF|HFpEF|HFmrEF|HFimpEF|\bCHF\b|cardiomyopathy|ventricular (?:systolic )?dysfunction|cardiac insufficiency"),
    ("IRON", r"ferric carboxymaltose|ferric derisomaltose|iron isomaltoside|iron sucrose|iron dextran|ferumoxytol|ferric gluconate|ferinject|"
             r"injectafer|venofer|monofer|intravenous(?:ly)?|\bi\.v\.|\biron\b|\bferric\b"),
    ("RANDOM", r"randomi[sz]\w*|placebo|double[- ]blind\w*|open[- ]label|usual care|standard of care"),
]
MARK = re.compile("|".join(f"(?P<{k}>{p})" for k, p in RULES), re.I)
TRIAL = re.compile(r"random|placebo", re.I)

CSS = """body{font:17px/1.55 Segoe UI,Arial,sans-serif;margin:0;padding:18px 22px;width:856px;background:#fff;color:#111}
.src{font-size:12px;color:#555;border-bottom:2px solid #333;padding-bottom:6px;margin-bottom:10px}
h1{font-size:21px;line-height:1.35;margin:6px 0}h2{font-size:13px;text-transform:uppercase;color:#444;margin:14px 0 2px}
.meta{font-size:13px;color:#555}p{margin:4px 0;white-space:pre-wrap}
mark{background:#fff176;box-shadow:0 3px 0 #e0a800;color:#000}
mark::after{content:attr(data-k);font:700 8px Arial;vertical-align:super;background:#000;color:#fff176;padding:0 2px;margin-left:1px}"""


def mark(s):
    out, last = [], 0
    for m in MARK.finditer(s):
        out += [html.escape(s[last:m.start()]), f'<mark data-k="{m.lastgroup}">{html.escape(m.group(0))}</mark>']
        last = m.end()
    out.append(html.escape(s[last:]))
    return "".join(out)


def card(r):
    body = "".join((f"<h2>{html.escape(h)}</h2>" if h else "") + f"<p>{mark(t)}</p>" for h, t in r["sections"] if t)
    return (f"<!doctype html><meta charset='utf-8'><style>{CSS}</style>"
            f"<div class='src'>Picture built from {r['source']} data for {html.escape(r['id'])}. It is not a screenshot of the website."
            " Yellow lines mark words only; they do not say the record is eligible.</div>"
            f"<h1>{mark(r['title'])}</h1><div class='meta'>{html.escape(r['meta'])}</div>"
            f"{body or '<p><b>No abstract or summary in this record.</b></p>'}")


def pubmed_records():
    out = []
    for r in json.loads((RAW / "pubmed_v11.json").read_text(encoding="utf-8")):
        meta = " · ".join(x for x in (r["journal"], r["year"], ", ".join(r["pubtypes"]), ", ".join(r["ncts"])) if x)
        out.append({"id": r["id"], "source": "PubMed", "title": r["title"] or "(no title)", "meta": meta,
                    "sections": r["abstract"], "url": f"https://pubmed.ncbi.nlm.nih.gov/{r['id']}/",
                    "trial": bool(TRIAL.search(" ".join(r["pubtypes"] + [r["title"]] + [t for _, t in r["abstract"]]))),
                    "year": r["year"]})
    return out


def registry_records():
    out = []
    for nct, s in json.loads((RAW / "ctgov_v11.json").read_text(encoding="utf-8")).items():
        p = s["protocolSection"]
        ident, design = p["identificationModule"], p.get("designModule", {})
        arms = p.get("armsInterventionsModule", {})
        info = design.get("designInfo", {})
        meta = " · ".join(x for x in (
            nct, p.get("statusModule", {}).get("overallStatus", ""), design.get("studyType", ""),
            f"allocation: {info.get('allocation', 'not stated')}",
            f"enrolment: {design.get('enrollmentInfo', {}).get('count', 'not stated')}") if x)
        sections = [
            ["Official title", ident.get("officialTitle", "")],
            ["Conditions", "; ".join(p.get("conditionsModule", {}).get("conditions", []))],
            ["Interventions", "\n".join(f"{i.get('type', '')}: {i.get('name', '')}" for i in arms.get("interventions", []))],
            ["Arms", "\n".join(f"{a.get('type', '')}: {a.get('label', '')}. {a.get('description', '')}" for a in arms.get("armGroups", []))],
            ["Brief summary", p.get("descriptionModule", {}).get("briefSummary", "")],
            ["Who can take part", p.get("eligibilityModule", {}).get("eligibilityCriteria", "")],
            ["Primary outcomes", "\n".join(o.get("measure", "") for o in p.get("outcomesModule", {}).get("primaryOutcomes", []))],
        ]
        out.append({"id": nct, "source": "ClinicalTrials.gov", "title": ident.get("briefTitle", "(no title)"), "meta": meta,
                    "sections": sections, "url": f"https://clinicaltrials.gov/study/{nct}",
                    "iron": bool(re.search(r"iron|ferric|ferumoxytol", json.dumps([ident, arms]), re.I)), "nct": nct})
    return out


def ordered(records, known):
    master = set(json.loads((RAW / "master_ids.json").read_text(encoding="utf-8")))

    def tier(r):
        if r["id"] in known:
            return 1
        if r["id"] in master:
            return 2 if r["trial"] else 3
        return 4 if r["trial"] else 5

    return sorted(records, key=lambda r: (tier(r), -int(r["year"] or 0), -int(r["id"])))


PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HF-14 screening: __NAME__</title><style>
body{font:15px/1.45 Segoe UI,Arial,sans-serif;margin:0;background:#eef0f2;color:#111}
header{position:sticky;top:0;background:#fff;border-bottom:1px solid #bbb;padding:8px 14px;z-index:2}
button,input,select{font:inherit;padding:7px 12px;border:1px solid #888;border-radius:6px;background:#fff;cursor:pointer}
input[type=text]{cursor:text}.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:4px 0}
.inc{background:#d8f3dc}.uns{background:#ffe8a3}.exc{background:#fde0dc}button.on{outline:3px solid #111}
main{max-width:920px;margin:12px auto;padding:0 8px}img{width:100%;border:1px solid #999;background:#fff}
#state{font-weight:700}
</style></head><body><header>
<div class="row"><b>HF-14 IV iron · __NAME__</b><label>Your name <input type="text" id="who" size="14"></label>
<select id="role"><option value="first">I am the reader</option><option value="second">I am checking disagreements</option></select>
<label id="loadfirst" hidden>Disagreements file <input type="file" id="first" accept=".csv"></label>
<span id="count"></span><a href="START-HERE.html" target="_blank">Instructions</a></div>
<div class="row" id="buttons">
<button class="inc" data-d="include">Include (I)</button><button class="uns" data-d="unsure">Unsure (U)</button>
<span>Exclude:</span>__REASONS__</div>
<div class="row"><button id="prev">&larr; Back</button><button id="next">Next &rarr;</button><button id="todo">Next undecided</button>
<input type="text" id="note" placeholder="note (optional)" size="28"><a id="link" target="_blank" rel="noopener">Open the source record</a>
<button id="export">Save my answers (CSV)</button><label>Resume from a saved file <input type="file" id="resume" accept=".csv"></label>
<span id="state"></span></div></header><main><img id="pic" alt=""></main>
<script>
const BATCH="__NAME__", ALL=__DATA__, REASONS=__KEYS__;
const $=id=>document.getElementById(id);
let list=ALL, i=0, ans={}, shown=Date.now();
const key=()=>["hf14",BATCH,$("role").value,$("who").value.trim().toLowerCase()].join(":");
function store(){localStorage.setItem(key(),JSON.stringify(ans))}
function load(){ans=JSON.parse(localStorage.getItem(key())||"{}");i=Math.max(0,list.findIndex(r=>!ans[r.id]));show()}
function show(){
  if(!list.length){$("count").textContent="No records to read in this batch";$("pic").removeAttribute("src");return}
  const r=list[i],a=ans[r.id];
  $("pic").src=r.img;$("pic").alt=r.title;$("link").href=r.url;$("note").value=a?a.note:"";
  $("count").textContent=`Record ${i+1} of ${list.length} · ${Object.keys(ans).length} decided`;
  $("state").textContent=a?`Your answer: ${a.decision}${a.reason?" – "+a.reason:""}`:"Not decided";
  document.querySelectorAll("[data-d]").forEach(b=>b.classList.toggle("on",!!a&&a.decision===b.dataset.d&&(b.dataset.r||"")===a.reason));
  shown=Date.now();window.scrollTo(0,0);
}
function decide(d,reason){
  if(!$("who").value.trim()){alert("Type your name first.");return}
  if(!list.length)return;
  const r=list[i],old=ans[r.id];
  ans[r.id]={decision:d,reason:reason||"",note:$("note").value,time:new Date().toISOString(),
    seconds:(old?old.seconds:0)+Math.min(600,Math.round((Date.now()-shown)/1000))};
  store();if(i<list.length-1)i++;show();
}
function cell(v){v=String(v??"");if(/^[=+@\t\r]/.test(v))v="'"+v;return '"'+v.replace(/"/g,'""')+'"'}
function parseCSV(t){const rows=[];let row=[],f="",q=false;
  for(let k=0;k<t.length;k++){const c=t[k];
    if(q){if(c=='"'){if(t[k+1]=='"'){f+='"';k++}else q=false}else f+=c}
    else if(c=='"')q=true;else if(c==","){row.push(f);f=""}else if(c=="\n"){row.push(f.replace(/\r$/,""));rows.push(row);row=[];f=""}else f+=c}
  if(f||row.length){row.push(f);rows.push(row)}
  const head=rows.shift()||[];return rows.map(r=>Object.fromEntries(head.map((h,k)=>[h,r[k]])))}
function exportCSV(){
  const h=["batch","record_id","source","decision","reason","note","reviewer","role","time_utc","seconds"];
  const rows=list.filter(r=>ans[r.id]).map(r=>{const a=ans[r.id];return [BATCH,r.id,r.source,a.decision,a.reason,a.note,$("who").value.trim(),$("role").value,a.time,a.seconds]});
  const blob=new Blob([[h,...rows].map(r=>r.map(cell).join(",")).join("\n")+"\n"],{type:"text/csv"});
  const u=URL.createObjectURL(blob),a=document.createElement("a");a.href=u;
  a.download=`HF14_${BATCH}_${$("role").value}_${$("who").value.trim().replace(/\W+/g,"-")}.csv`;
  document.body.appendChild(a);a.click();a.remove();URL.revokeObjectURL(u);
}
document.querySelectorAll("[data-d]").forEach(b=>b.onclick=()=>decide(b.dataset.d,b.dataset.r));
$("prev").onclick=()=>{if(i>0){i--;show()}};$("next").onclick=()=>{if(i<list.length-1){i++;show()}};
$("todo").onclick=()=>{const n=list.findIndex(r=>!ans[r.id]);if(n<0)alert("All records in this batch are decided. Save your answers.");else{i=n;show()}};
$("export").onclick=exportCSV;$("who").onchange=load;
$("role").onchange=()=>{$("loadfirst").hidden=$("role").value!=="second";list=$("role").value==="second"?[]:ALL;i=0;load()};
$("first").onchange=async e=>{const rows=parseCSV(await e.target.files[0].text());
  const keep=new Set(rows.filter(r=>r.batch===BATCH).map(r=>r.record_id));
  list=ALL.filter(r=>keep.has(r.id));i=0;load()};
$("resume").onchange=async e=>{const rows=parseCSV(await e.target.files[0].text()).filter(r=>r.batch===BATCH);
  if(!rows.length){alert("That file has no answers for this batch.");return}
  $("who").value=rows[0].reviewer;for(const r of rows)ans[r.record_id]={decision:r.decision,reason:r.reason,note:r.note,time:r.time_utc,seconds:+r.seconds||0};
  store();i=Math.max(0,list.findIndex(r=>!ans[r.id]));show()};
document.addEventListener("keydown",e=>{if(/INPUT|SELECT/.test(e.target.tagName)||e.ctrlKey||e.metaKey||e.altKey)return;
  const k=e.key.toLowerCase();
  if(k==="i")decide("include");else if(k==="u")decide("unsure");else if(REASONS[k])decide("exclude",REASONS[k]);
  else if(k==="arrowleft")$("prev").click();else if(k==="arrowright")$("next").click()});
load();
</script></body></html>"""

REASONS = {"1": "no heart failure", "2": "no intravenous iron", "3": "not a randomised trial",
           "4": "review or opinion", "5": "animal or laboratory"}


def page(name, data):
    buttons = "".join(f'<button class="exc" data-d="exclude" data-r="{v}">{k} {v}</button>' for k, v in REASONS.items())
    safe = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return (PAGE.replace("__NAME__", name).replace("__REASONS__", buttons)
            .replace("__KEYS__", json.dumps(REASONS)).replace("__DATA__", safe))


def shoot(pg, markup, path):
    pg.set_content(markup)
    img = Image.open(io.BytesIO(pg.screenshot(full_page=True))).convert("RGB")
    img.save(path, "WEBP", quality=55)


PRACTICE = {
    "id": "PRACTICE (invented example)", "source": "PubMed", "url": "#", "meta": "Invented for training. Not a real study.",
    "title": "Intravenous ferric carboxymaltose in chronic heart failure with iron deficiency: a practice example",
    "sections": [["Methods", "Adults with heart failure and iron deficiency were randomised to intravenous ferric carboxymaltose or placebo."],
                 ["Results", "This is an invented record used only to show how the screen works."]],
}


def instructions(pw_page, out, batches, n_pubmed, n_reg):
    """START-HERE.html with real screenshots of the tool, numbered yellow lines drawn on them."""
    shoot(pw_page, card(PRACTICE), out / "images" / "practice.webp")
    (out / "practice.html").write_text(page("practice", [dict(id=PRACTICE["id"], source="PubMed", url="#",
                                       title=PRACTICE["title"], img="images/practice.webp")]), encoding="utf-8")
    pw_page.set_viewport_size({"width": 1100, "height": 760})
    pw_page.goto((out / "practice.html").resolve().as_uri())
    pw_page.fill("#who", "Your name")
    pw_page.press("#who", "Tab")
    spots = [("#who", "1"), ("#role", "2"), ("#pic", "3"), ("[data-d=include]", "4"), ("[data-d=unsure]", "5"),
             ("[data-d=exclude]", "6"), ("#export", "7")]
    boxes = {n: pw_page.locator(sel).first.bounding_box() for sel, n in spots}
    img = Image.open(io.BytesIO(pw_page.screenshot())).convert("RGB")
    d = ImageDraw.Draw(img)
    font = ImageFont.truetype("arialbd.ttf", 17)
    for n, b in boxes.items():
        x0, y0, x1, y1 = b["x"], b["y"], b["x"] + b["width"], min(b["y"] + b["height"], 750)
        if n == "6":
            x1 = max(pw_page.locator("[data-d=exclude]").nth(k).bounding_box()["x"]
                     + pw_page.locator("[data-d=exclude]").nth(k).bounding_box()["width"] for k in range(5))
        d.rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], outline=(240, 185, 0), width=4)
        d.ellipse([x0 - 14, y0 - 14, x0 + 10, y0 + 10], fill=(255, 235, 59), outline=(0, 0, 0), width=2)
        d.text((x0 - 2, y0 - 2), n, fill=(0, 0, 0), font=font, anchor="mm")
    img.save(out / "images" / "howto.png")
    pw_page.set_viewport_size({"width": 900, "height": 600})
    links = "".join(f'<li><a href="{f}">{f[:-5]}</a>: {c} records ({s})</li>' for f, c, s in batches)
    minutes = round((n_pubmed + n_reg) * 20 / 60)
    (out / "START-HERE.html").write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>HF-14 screening: start here</title>
<style>body{{font:16px/1.55 Segoe UI,Arial,sans-serif;max-width:1000px;margin:24px auto;padding:0 16px}}img{{max-width:100%;border:1px solid #999}}
table{{border-collapse:collapse}}td,th{{border:1px solid #999;padding:6px 10px;vertical-align:top;text-align:left}}
mark{{background:#fff176;box-shadow:0 3px 0 #e0a800}}</style></head><body>
<h1>Intravenous iron in heart failure: screening titles and abstracts</h1>
<p>Protocol 1.1, lead Bilaal Dar. {n_pubmed} PubMed records and {n_reg} ClinicalTrials.gov studies, searched 12 December 2026.
At 20 seconds a record, that is about {minutes} minutes of reading.</p>
<p><b>The question:</b> adults with <mark>heart failure</mark> and iron deficiency, <mark>intravenous iron</mark> compared with placebo,
usual care, no iron or oral iron, in a <mark>randomised trial</mark>.</p>
<h2>The screen, step by step</h2><p><a href="practice.html">Try the practice record</a> first.</p>
<img src="images/howto.png" alt="The screening page with numbered parts">
<ol><li>Type your name. Use the same spelling every time.</li>
<li>Leave the second box on "I am the reader".</li>
<li>Read the picture. Yellow lines mark words about heart failure (HF), iron (IRON) and randomisation (RANDOM). A marked word can be wrong for us
("no heart failure", "oral iron"), and a missing mark proves nothing.</li>
<li><b>Include</b> (key I) if all three look met.</li>
<li><b>Unsure</b> (key U) if anything is not stated or you doubt it.</li>
<li><b>Exclude</b> (keys 1-5) only if the record clearly shows the reason.</li>
<li><b>Save your answers</b> at the end of every sitting and send the file to the lead. Answers are kept in this browser only.</li></ol>
<h2>What to do with common cases</h2>
<table><tr><th>You see</th><th>Answer</th></tr>
<tr><td>Design paper, baseline paper, subgroup or follow-up of an eligible trial</td><td>Include</td></tr>
<tr><td>Conference abstract or ongoing / registered trial that fits</td><td>Include</td></tr>
<tr><td>Trial of anaemia in heart failure giving intravenous iron, iron deficiency not stated</td><td>Unsure</td></tr>
<tr><td>A wider trial (kidney disease, surgery) that may report people with heart failure</td><td>Unsure</td></tr>
<tr><td>"Iron" given, route not stated</td><td>Unsure</td></tr>
<tr><td>Oral iron only</td><td>Exclude: no intravenous iron</td></tr>
<tr><td>Two doses or two preparations of intravenous iron, nothing else compared</td><td>Include (recorded, not pooled)</td></tr>
<tr><td>Systematic review, meta-analysis, editorial, guideline</td><td>Exclude: review or opinion</td></tr>
<tr><td>Observational study, registry, case report</td><td>Exclude: not a randomised trial</td></tr>
<tr><td>Iron overload, thalassaemia, animals, cells</td><td>Exclude with the clearest reason</td></tr></table>
<h2>Who reads what</h2><p><b>Two people each read every record</b>, without seeing each other's answers. Both choose "I am the reader".
Records where one of you excludes and the other does not are then settled together or by a third person, who chooses "I am checking
disagreements", loads the disagreements file and sees those records only, with no earlier answers shown.</p>
<h2>The two sets</h2><p>Work in this order.</p><ol>{links}</ol>
<h2>Rules</h2><p>Keep this folder private: it contains abstracts that may be copyrighted. Within this set no record has been removed by AI, and no
AI judgement is shown.</p></body></html>""", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--limit", type=int, help="records per source, for a trial build")
    ap.add_argument("--known", required=True, help="studies.csv of earlier reviews' included reports (reading order only)")
    args = ap.parse_args()
    out = Path(args.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    with open(args.known, encoding="utf-8") as f:
        known = {r["report_pmid"] for r in csv.DictReader(f) if r["report_pmid"] and r["status"] == "included"}
    pubmed = ordered(pubmed_records(), known)
    registry = sorted(registry_records(), key=lambda r: (not r["iron"], r["nct"]))
    if args.limit:
        pubmed, registry = pubmed[:args.limit], registry[:args.limit]
    groups = [(f"batch{n // BATCH + 1:02d}", pubmed[n:n + BATCH], "PubMed") for n in range(0, len(pubmed), BATCH)]
    groups.insert(1, ("registry", registry, "ClinicalTrials.gov"))
    done, batches = 0, []
    with sync_playwright() as p:
        browser = p.chromium.launch()
        pg = browser.new_page(viewport={"width": 900, "height": 600})
        for name, records, source in groups:
            data = []
            for r in records:
                img = out / "images" / f"{r['id']}.webp"
                if not img.exists():
                    shoot(pg, card(r), img)
                data.append({"id": r["id"], "source": r["source"], "url": r["url"], "title": r["title"], "img": f"images/{r['id']}.webp"})
                done += 1
                if done % 500 == 0:
                    print(done, "pictures", flush=True)
            (out / f"{name}.html").write_text(page(name, data), encoding="utf-8")
            batches.append((f"{name}.html", len(data), source))
        instructions(pg, out, batches, len(pubmed), len(registry))
        browser.close()
    print(json.dumps({"pictures": done, "batches": [(f, c) for f, c, _ in batches]}))


if __name__ == "__main__":
    main()
