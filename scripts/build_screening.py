"""Build the HF-14 title/abstract screening pack: record text on the left, the rules on the right, lines joining marked words to rules.
Input: local/raw (from tight_set.py). Output folder holds abstracts, so it is never committed.
Usage: python scripts/build_screening.py OUTPUT_DIR --known studies.csv"""
import argparse
import csv
import io
import json
import re
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "local" / "raw"
BATCH = 400
TRIAL = re.compile(r"random|placebo", re.I)


def clean(t):
    """Drop registry markdown escapes and stray formatting tags."""
    return re.sub(r"</?(?:p|i|b|u|em|sub|sup)>", "", re.sub(r"\\([<>*\[\]_~#^()-])", r"\1", t))


GLANCE = re.compile(r"systematic review|meta-analys|\breview\b|thalass|chelat|iron overload", re.I)


NOISE_TYPES = ("Journal Article", "Research Support")


def title_of(t):
    t = t or ""
    if "[Not Available]" in t or not t:
        return "Title not available: open the original record"
    return t + " (not in English)" if t.startswith("[") else t


def pubmed_records():
    out = []
    for r in json.loads((RAW / "pubmed_v11.json").read_text(encoding="utf-8")):
        types = ", ".join(t for t in r["pubtypes"] if not t.startswith(NOISE_TYPES))
        ncts = ", ".join(r["ncts"][:3]) + (f" +{len(r['ncts']) - 3} more" if len(r["ncts"]) > 3 else "")
        meta = " · ".join(x for x in (r["journal"], r["year"], types, ncts) if x)
        out.append({"id": r["id"], "source": "PubMed", "title": title_of(r["title"]), "meta": meta,
                    "sections": [["" if h.upper() == "UNLABELLED" or h.upper().startswith("CLINICALTRIALS") else h, clean(t)] for h, t in r["abstract"]], "url": f"https://pubmed.ncbi.nlm.nih.gov/{r['id']}/",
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
            nct, p.get("statusModule", {}).get("overallStatus", "").replace("_", " ").lower(),
            f"allocation: {info.get('allocation', 'not stated')}",
            f"enrolment: {design.get('enrollmentInfo', {}).get('count', 'not stated')}") if x)
        sections = [
            ["Official title", ident.get("officialTitle", "")],
            ["Conditions", "; ".join(p.get("conditionsModule", {}).get("conditions", []))],
            ["Interventions", "\n".join(f"{i.get('type', '')}: {i.get('name', '')}" for i in arms.get("interventions", []))],
            ["Brief summary", p.get("descriptionModule", {}).get("briefSummary", "")],
            ["Arms", "\n".join(f"{a.get('type', '')}: {a.get('label', '')}. {a.get('description', '')}" for a in arms.get("armGroups", []))],
            ["Who can take part", p.get("eligibilityModule", {}).get("eligibilityCriteria", "")],
            ["Primary outcomes", "\n".join(o.get("measure", "") for o in p.get("outcomesModule", {}).get("primaryOutcomes", []))],
            ["Secondary outcomes", "\n".join(o.get("measure", "") for o in p.get("outcomesModule", {}).get("secondaryOutcomes", []))],
        ]
        out.append({"id": nct, "source": "ClinicalTrials.gov", "title": ident.get("briefTitle", "(no title)"), "meta": meta,
                    "sections": [[h, clean(t)] for h, t in sections], "url": f"https://clinicaltrials.gov/study/{nct}",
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

    return sorted(records, key=lambda r: (bool(GLANCE.search(r["title"])), tier(r), -int(r["year"] or 0), -int(r["id"])))


# The five rules. "yes" words suggest the rule may be met; "warn" words suggest it may not. Words only: the reader decides.
RULES = [
    {"n": 1, "title": "Heart failure", "ask": "Are the people in it patients with heart failure?",
     "reason": "no adults with heart failure", "button": "No adults with heart failure",
     "hint": "Another illness, some may have heart failure: Unsure.",
     "yes": r"(?<!with (?:or|and|and/or) without )heart failure|cardiac failure|HFrEF|HFpEF|HFmrEF|HFimpEF|\bCHF\b|cardiomyopathy|ventricular (?:systolic )?dysfunction|cardiac insufficiency",
     "warn": r"(?<!with and )(?<!with or )(?:without|no) (?:a history of )?heart failure"},
    {"n": 2, "title": "Iron into a vein", "ask": "Is iron given intravenously (drip or injection)?",
     "reason": "no intravenous iron", "button": "No intravenous iron",
     "hint": "Vein vs tablets counts. Not if both groups get the same, rescue only, or only with EPO in one group.",
     "yes": r"ferric carboxymaltose|ferric derisomaltose|iron isomaltoside|iron sucrose|iron dextran|ferumoxytol|ferric gluconate|"
            r"ferinject|injectafer|venofer|monofer|\bi\.?v\.? (?:iron|ferric)|intravenous(?:ly)?\s*[(\[]i\.?v\.?[)\]]\s*(?:iron|ferric)|intravenous(?:ly)? iron\b|"
            r"(?<=\b(?:iron|ferric)\b[^.]{0,60})intravenous(?:ly)?(?!\W*(?:\[IV\]\W*)?(?:epoetin|EPO\b|erythropoie))|"
            r"intravenous(?:ly)?(?!\W*(?:\[IV\]\W*)?(?:epoetin|EPO\b|erythropoie))(?=[^.]{0,60}\b(?:iron|ferric|ferumoxytol))",
     "warn": r"oral(?:ly)? (?:iron|ferrous|ferric)|oral iron|ferrous (?:sulph?ate|fumarate|gluconate)|sucrosomial|ferric maltol|iron overload|thalass\w+|chelat\w+"},
    {"n": 3, "title": "Randomised trial", "ask": "Were people put into groups at random?",
     "reason": "not a randomised trial", "button": "Not randomised",
     "hint": "Design paper or follow-up of a randomised trial also counts.",
     "yes": r"(?<!\b(?:future|further|prior|previous|recent) )randomi[sz]\w*|randomly (?:assigned|allocated|divided)|(?:assigned|allocated|divided) randomly|placebo(?:[- ]controlled)?|double[- ]blind\w*|open[- ]label",
     "warn": r"retrospective\w*|observational|case reports?|case series|cohort study|cross-sectional|single[- ]arm|non-randomi[sz]ed|budget[- ]impact"},
    {"n": 4, "title": "Review or opinion", "ask": "Review, meta-analysis, editorial or guideline?",
     "reason": "review or opinion", "button": "It is a review or opinion",
     "hint": "Summary of others: exclude. Meeting report, letter, pooled patients: Unsure.",
     "yes": None, "warn": r"systematic review|meta-analys[ie]s|narrative review|\breview\b|editorial|(?<!implement\w+ (?:\w+ )?)guidelines?(?![- ](?:recommended|directed|based))|consensus statement"},
    {"n": 5, "title": "Animals or cells", "ask": "Is it only in animals or cells? If yes, exclude.",
     "reason": "animal or laboratory", "button": "Animals or cells only",
     "yes": None, "warn": r"\brats?\b|\bmice\b|\bmouse\b|in vitro|porcine|canine|murine|cultured cells"},
]

# Invented records for training, with the right answer and the reason for it.
PRACTICE = [
    {"id": "PRACTICE-1", "title": "Intravenous ferric carboxymaltose in chronic heart failure with iron deficiency",
     "text": "Adults with heart failure and iron deficiency were randomised to intravenous ferric carboxymaltose or placebo. We measured walking distance.",
     "answer": "include", "why": "Rules 1, 2 and 3 are all met, and it is not a review or an animal study."},
    {"id": "PRACTICE-2", "title": "Oral iron in heart failure with reduced ejection fraction",
     "text": "Patients with heart failure were randomised to oral iron tablets or placebo for 16 weeks.",
     "answer": "exclude: no intravenous iron", "why": "The iron is only taken by mouth, so rule 2 is clearly not met."},
    {"id": "PRACTICE-3", "title": "Intravenous iron sucrose compared with oral iron in heart failure",
     "text": "Patients with heart failure and iron deficiency were randomised to intravenous iron sucrose or oral iron tablets.",
     "answer": "include", "why": "One group gets iron into a vein. Oral iron is only the comparison."},
    {"id": "PRACTICE-4", "title": "Intravenous iron in heart failure: a systematic review and meta-analysis",
     "text": "We searched databases for randomised trials of intravenous iron in heart failure and pooled the results.",
     "answer": "exclude: review or opinion", "why": "It has all the right words, but it is a review, not a trial (rule 4)."},
    {"id": "PRACTICE-5", "title": "Ferric derisomaltose in heart failure: results of a randomised trial",
     "text": "Guidelines suggest more evidence is needed. We randomised patients with heart failure to intravenous ferric derisomaltose or usual care.",
     "answer": "include", "why": "Mentioning guidelines or reviews in the background does not make a trial a review."},
    {"id": "PRACTICE-6", "title": "Intravenous iron before heart valve surgery: a randomised trial",
     "text": "Adults waiting for valve surgery were randomised to intravenous iron or placebo. We recorded blood transfusions.",
     "answer": "unsure", "why": "Some valve patients have heart failure and the record does not say. Do not exclude."},
    {"id": "PRACTICE-7", "title": "Treatment of anaemia in heart failure with iron",
     "text": "Patients with heart failure and anaemia received iron or usual care.",
     "answer": "unsure", "why": "It does not say how the iron was given or whether groups were random. Nothing is clearly wrong."},
    {"id": "PRACTICE-8", "title": "Intravenous iron sucrose in adults on dialysis",
     "text": "Adults on dialysis without heart failure were randomised to intravenous iron sucrose or usual care.",
     "answer": "exclude: no adults with heart failure", "why": "The record says they do not have heart failure (rule 1)."},
    {"id": "PRACTICE-9", "title": "Intravenous iron in heart failure: a retrospective cohort study",
     "text": "We looked back at hospital records of patients with heart failure who had or had not received intravenous iron.",
     "answer": "exclude: not a randomised trial", "why": "Nobody was put into groups at random (rule 3)."},
]

CSS = r"""*{box-sizing:border-box}body{font:15px/1.45 Segoe UI,Arial,sans-serif;margin:0;background:#eceef1;color:#111}
header{position:sticky;top:0;z-index:3;background:#17324d;color:#fff;padding:7px 14px;display:flex;gap:10px;flex-wrap:wrap;align-items:center}
header a{color:#ffe27a}header input[type=text],header select{font:inherit;padding:3px 7px}header button{font:inherit;padding:3px 9px;cursor:pointer}
#steps{background:#fff8d6;border-bottom:1px solid #d8c36a;padding:6px 14px;font-size:14px}
#wrap{display:grid;grid-template-columns:minmax(0,1fr) 390px;gap:70px;padding:14px 16px;max-width:1300px;margin:0 auto;align-items:start}
article{background:#fff;border:1px solid #bbb;border-radius:8px;padding:12px 20px;line-height:1.6;min-width:0}
article h1{font-size:19px;line-height:1.5;margin:0 0 4px}article h2{font-size:12px;text-transform:uppercase;color:#555;margin:12px 0 0}
article p{margin:2px 0;white-space:pre-wrap;overflow-wrap:anywhere}.meta{font-size:12.5px;color:#555}
mark{color:#000;padding:0 1px;border-radius:2px}mark.yes{background:#fff06a;box-shadow:0 2px 0 #d99a00}
mark.warn{background:#ffd0cc;text-decoration:underline wavy #c62828;text-underline-offset:3px}
mark sup{font:700 10px Arial;background:#111;color:#fff;border-radius:6px;padding:0 3px;margin-left:1px}
aside{position:sticky;top:52px;max-height:calc(100vh - 56px);overflow:auto}
.rule{background:#fff;border:2px solid #999;border-radius:8px;padding:2px 9px 3px;margin-bottom:4px;line-height:1.3}
.rule.has-yes{border-color:#8a6100}.rule.has-warn{border-color:#c62828;border-style:dashed}.rule.has-both{border-color:#e65100;background:#fff3e0}
.rule .hint{font-size:12px;color:#333;line-height:1.25}
#warn{width:100%;background:#ffe0b2;color:#111;border:2px solid #e65100;border-radius:6px;padding:4px 10px;font-weight:700;cursor:pointer}\n#warn.ok{background:#d7f0dc;border-color:#2e7d32}button:focus-visible{outline:3px dashed #1565c0;outline-offset:3px}\n#status{display:flex;gap:10px;flex-wrap:wrap;align-items:center}
#more{position:relative}#more summary{cursor:pointer}#more>div{position:absolute;right:0;top:24px;background:#17324d;border:1px solid #fff;border-radius:6px;padding:10px;display:flex;flex-direction:column;gap:8px;width:330px}
#last{font-size:12.5px}#last button{cursor:pointer}article details summary{cursor:pointer;font-size:13px;color:#1565c0;margin-top:8px}
.rule b.num{display:inline-block;background:#111;color:#fff;border-radius:50%;width:20px;height:20px;text-align:center;line-height:20px;margin-right:6px;font-size:13px}
.rule .ask{font-size:12.5px;line-height:1.3}.rule .found{font-size:12px;color:#555}
.rule button{font:600 13px Segoe UI,Arial;background:#fde0dc;border:1px solid #c62828;border-radius:6px;padding:1px 9px;cursor:pointer;margin-top:2px}
.rule .head{display:flex;align-items:center}.rule .head button{margin:0 0 0 auto}
.group{font:700 11px Arial;text-transform:uppercase;margin:2px 0}
.big{display:flex;gap:6px;margin-bottom:3px}.big button{flex:1;font:700 15px Segoe UI,Arial;padding:4px 4px;border-radius:8px;cursor:pointer}
.big small{display:block;font-weight:400;font-size:11.5px}
.inc{background:#c9efd0;border:2px solid #2e7d32}.uns{background:#ffe8a3;border:2px solid #b8860b}
button.on{outline:4px solid #111}#state{font-weight:700;margin:2px 0}
#feedback{background:#e3f0ff;border:2px solid #1565c0;border-radius:8px;padding:8px 10px;margin-bottom:6px}
#lines{position:fixed;left:0;top:0;width:100vw;height:100vh;pointer-events:none;z-index:2}
#note{width:100%;font:13px Segoe UI,Arial;padding:3px 6px;margin-bottom:4px}
#status{font-size:13px;line-height:1.3}#state{margin:0}
@media(max-width:900px){.big{position:fixed;left:0;right:0;bottom:0;z-index:4;background:#fff;padding:6px;margin:0}body{padding-bottom:80px}#more>div{position:fixed;left:8px;right:auto;top:60px}#wrap{grid-template-columns:1fr;gap:10px}aside{position:static;max-height:none}#lines{display:none}}"""

PAGE = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>HF-14 screening: __NAME__</title><style>__CSS__</style></head><body>
<header><b>IV iron · __NAME__</b>
<label>Your name <input type="text" id="who" size="12" autocomplete="off"></label>
<span id="count"></span><button id="prev">&larr; Back</button><button id="next">Next &rarr;</button>
<button id="export">Save my answers</button>
<details id="more"><summary>More</summary><div><button id="todo">Next unanswered</button>
<select id="role" autocomplete="off"><option value="first">I am the reader</option><option value="second">I am checking disagreements</option></select>
<label id="loadfirst" hidden>Disagreements file <input type="file" id="first" accept=".csv"></label>
<label>Resume from a saved file <input type="file" id="resume" accept=".csv"></label></div></details>
<a href="START-HERE.html" target="_blank">Help</a><div id="warn" role="alert" title="click to close" hidden></div></header>
<div id="steps"><b>What to do:</b> follow each line from a marked word to its rule. <b>Clearly breaks a rule?</b> Press that rule's red button.
<b>Meets rules 1, 2 and 3?</b> Press Include. <b>Not sure, or not said?</b> Press Unsure.</div>
<div id="wrap"><article id="rec"></article>
<aside><div id="feedback" hidden></div>
<input type="text" id="note" placeholder="Note (optional): write it BEFORE you choose" aria-label="Note">
<div class="big"><button class="inc" data-d="include">Include (I)<small>1, 2, 3 met; not 4 or 5</small></button>
<button class="uns" data-d="unsure">Unsure (U)<small>in doubt, or not stated</small></button></div>
<div id="status" aria-live="polite"><span id="state"></span><span id="last"></span></div><div id="rules"></div>
<a id="link" target="_blank" rel="noopener">Open the original record (needs internet)</a></aside></div>
<svg id="lines"></svg>
<script>
const BATCH="__NAME__", ALL=__DATA__, RULES=__RULES__, PRACTICE=__PRACTICE__;
const $=id=>document.getElementById(id);
let list=ALL, i=0, ans={}, shown=Date.now(), last=null;
const el=(tag,text,cls)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;if(cls)e.className=cls;return e};
const patterns=[];for(const r of RULES)for(const kind of ["warn","yes"])if(r[kind])patterns.push({n:r.n,kind,src:r[kind]});
const MARK=new RegExp(patterns.map(p=>"("+p.src+")").join("|"),"gi");
// Record text is inserted as text nodes only, never as HTML.
// Where a word sits matters: review, animal and design warnings count only in the title or record-type line.
const RANDOM=/(?<!non-)(?<!non)randomi[sz]/i;
let numbered=new Set();
function marked(parent,s,where,isRandom){let last=0;for(const m of s.matchAll(MARK)){
    const p=patterns[m.slice(1).findIndex(x=>x!==undefined)];
    if(where==="body"&&p.n===2&&/overload/i.test(m[0]))continue;
    if(p.kind==="warn"&&p.n>2&&(where==="body"||(p.n===3&&isRandom&&!/non-?randomi/i.test(m[0]))))continue;
    parent.append(s.slice(last,m.index));const k=el("mark",m[0],p.kind);k.dataset.rule=p.n;k.dataset.kind=p.kind;
    if(!numbered.has(p.n+p.kind)){numbered.add(p.n+p.kind);const n=el("sup",p.n);n.setAttribute("aria-hidden","true");k.append(n)}
    parent.append(k);last=m.index+m[0].length}
  parent.append(s.slice(last))}
const key=()=>["hf14v2",BATCH,$("role").value,$("who").value.trim().toLowerCase()].join(":");
let drafts={};
let lock=0;
function warn(msg,ok){$("warn").textContent=msg;$("warn").hidden=!msg;$("warn").className=ok?"ok":"";
  requestAnimationFrame(()=>{document.querySelector("aside").style.top=document.querySelector("header").offsetHeight+4+"px";draw()})}
function read(){try{return JSON.parse(localStorage.getItem(key())||"{}")}
  catch(e){warn("This browser cannot keep answers. Use another browser, or press Save my answers before closing.");return {}}}
// Only the record just answered is written, so a second open tab cannot wipe other answers.
function store(id){if(PRACTICE)return;
  try{const all=JSON.parse(localStorage.getItem(key())||"{}");if(ans[id])all[id]=ans[id];else delete all[id];
    localStorage.setItem(key(),JSON.stringify(all));for(const k in all)if(!(k in ans))ans[k]=all[k]}
  catch(e){warn("NOT SAVED in this browser. Press Save my answers now.")}}
function load(){last=null;drafts={};ans=PRACTICE?ans:read();i=Math.max(0,list.findIndex(r=>!ans[r.id]));show()}
addEventListener("storage",e=>{if(!PRACTICE&&e.key===key()){ans=Object.assign({},ans,read());show()}});
function show(){
  numbered=new Set();const box=$("rec");box.textContent="";$("rules").textContent="";$("feedback").hidden=true;
  document.querySelectorAll(".big button").forEach(b=>b.disabled=!list.length);
  if(!list.length){$("count").textContent="No records to read";if($("role").value==="second")box.textContent="Open More (top of the page) and load disagreements.csv.";draw();return}
  const r=list[i],a=ans[r.id];
  const isRandom=RANDOM.test(r.title+" "+r.meta);
  const h=el("h1");marked(h,r.title,"title",isRandom);box.append(h);const m=el("div",undefined,"meta");marked(m,r.meta,"title",isRandom);box.append(m);
  for(const [head,text] of r.sections){if(!text)continue;
    // long registry parts are folded and unmarked: their words are often about who is kept out of a trial
    if(head==="Who can take part"||head==="Secondary outcomes"){const d=el("details");d.append(el("summary",head+" (open if needed)"),el("p",text));box.append(d);continue}
    if(head)box.append(el("h2",head));const p=el("p");marked(p,text,"body",isRandom);box.append(p)}
  if(!r.sections.some(s=>s[1]))box.append(el("p","This record has no abstract. Judge from the title; if unsure, press Unsure."));
  let group="";
  for(const rule of RULES){
    const g=rule.n<4?"To include, all three must be met":"Exclude straight away if";
    if(g!==group){group=g;$("rules").append(el("div",g,"group"))}
    const found=[...box.querySelectorAll(`mark[data-rule="${rule.n}"]`)],yes=found.some(x=>x.dataset.kind==="yes"),warn=found.some(x=>x.dataset.kind==="warn");
    const both=rule.n===2&&yes&&warn, onlyWarn=warn&&!yes;
    const c=el("div",undefined,"rule"+(both?" has-both":warn?" has-warn":yes?" has-yes":""));c.id="rule"+rule.n;
    const t=el("div");t.append(el("b",rule.n,"num"),el("strong",rule.title));c.append(t,el("div",rule.ask,"ask"));
    if(rule.hint)c.append(el("div",rule.hint,"hint"));
    if(both)c.append(el("div","IV and tablet iron both mentioned. Did any group get IV iron as the tested treatment?","found"));
    else if(rule.n===1&&!yes&&r.sections.some(([h,t])=>(h==="Who can take part"||h==="Secondary outcomes")&&/heart failure|cardiac failure|HFpEF|HFrEF/i.test(t)))
      c.append(el("div","A folded part mentions heart failure: open it (it may say they are NOT allowed).","found"));
    else if(onlyWarn)c.append(el("div","Warning word marked: check it.","found"));
    else if(rule.n<4&&!yes&&!warn)c.append(el("div","No word marked. Read the text; do not exclude for that alone.","found"));
    const b=el("button",rule.n<4?`${rule.button} – exclude (${rule.n})`:`Exclude (${rule.n})`);b.dataset.d="exclude";b.dataset.r=rule.reason;b.onclick=e=>{if(e.detail<2)decide("exclude",rule.reason)};
    if(rule.n<4)c.append(b);else{t.className="head";t.append(b)}$("rules").append(c)}
  $("link").href=r.url;$("link").hidden=PRACTICE;$("note").value=a?a.note:drafts[r.id]||"";document.querySelector("aside").scrollTop=0;
  $("count").textContent=`Record ${i+1} of ${list.length} · ${Object.keys(ans).length} answered`;
  $("state").textContent=a?`Your answer: ${a.decision}${a.reason?" – "+a.reason:""}`:"Not answered yet";
  document.querySelectorAll("[data-d]").forEach(b=>b.classList.toggle("on",!!a&&a.decision===b.dataset.d&&(b.dataset.r||"")===a.reason));
  if(PRACTICE&&a){const given=a.decision+(a.reason?": "+a.reason:""),ok=given===r.answer;
    $("feedback").hidden=false;$("feedback").textContent=`${ok?"Correct.":"Not quite."} The answer is “${r.answer}”. ${r.why}${i<list.length-1?" Press Next.":" Practice finished."}`}
  if(!PRACTICE&&list.every(x=>ans[x.id]))$("state").textContent="All answered. Now press Save my answers.";
  if(PRACTICE&&a&&i===list.length-1){const go=el("a"," Next: start set 1 (type your name first)");go.href="batch01.html";$("feedback").append(go)}
  $("last").textContent="";
  $("prev").disabled=i===0;$("next").disabled=i===list.length-1;lock=Date.now();
  if(last&&!PRACTICE){$("last").append(`Saved record ${last.i+1}: ${last.text}. `);const u=el("button","Undo (Z)");u.onclick=undo;$("last").append(u)}
  document.querySelector("aside").style.top=document.querySelector("header").offsetHeight+4+"px";
  shown=Date.now();window.scrollTo(0,0);draw();
}
function undo(){if(!last)return;if(last.prev)ans[last.id]=last.prev;else delete ans[last.id];store(last.id);i=last.i;last=null;show()}
// One line per rule and colour, from the first marked word on screen to the rule box.
function draw(){
  const svg=$("lines");svg.textContent="";const art=$("rec").getBoundingClientRect(),panel=document.querySelector("aside").getBoundingClientRect();
  const floor=Math.max(document.querySelector("header").getBoundingClientRect().bottom,$("steps").getBoundingClientRect().bottom);
  const add=(tag,attrs)=>{const e=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const k in attrs)e.setAttribute(k,attrs[k]);svg.append(e)};
  let prev=0;const used=[];
  for(const rule of RULES)for(const kind of ["yes","warn"]){
    const seen=[...$("rec").querySelectorAll(`mark[data-rule="${rule.n}"][data-kind="${kind}"]`)]
      .filter(x=>{const b=x.getClientRects()[0];return b&&b.top>floor&&b.bottom<innerHeight});
    const free=x=>used.every(u=>Math.abs(u-x.getClientRects()[0].bottom)>8), right=x=>x.getClientRects()[0].right;
    const below=x=>x.getClientRects()[0].bottom>=prev-8;
    const fair=x=>!/(future|further|prior|previous|history of|without)\W*$/i.test((x.previousSibling?.textContent||"").slice(-25));
    const w=seen.sort((a,b)=>(fair(b)-fair(a))||(below(b)-below(a))||(free(b)-free(a))||(a.getClientRects()[0].bottom-b.getClientRects()[0].bottom)||(right(b)-right(a)))[0];
    const card=$("rule"+rule.n);if(!w||!card)continue;const c=card.getBoundingClientRect();
    const cy=c.top+(kind==="yes"?14:32),cx=c.left-2;if(cy<panel.top||cy>Math.min(panel.bottom,innerHeight))continue;
    const b=w.getClientRects()[0],y=b.bottom+2;used.push(b.bottom);
    const gx=art.right+2,col=kind==="yes"?"#d99a00":"#c62828";
    prev=b.bottom;
    add("line",{x1:b.right-4,y1:y,x2:art.right,y2:y,stroke:col,"stroke-width":1,opacity:.25,"stroke-dasharray":kind==="yes"?"none":"5 3"});
    add("path",{d:`M ${art.right} ${y} L ${gx} ${y} C ${gx+25} ${y}, ${cx-30} ${cy}, ${cx} ${cy}`,fill:"none",stroke:col,"stroke-width":2.5,
      "stroke-dasharray":kind==="yes"?"none":"7 4","data-rule":rule.n});
    add("circle",{cx:cx,cy:cy,r:4.5,fill:col});
  }
}
function decide(d,reason){
  if(!PRACTICE&&!$("who").value.trim()){alert("Type your name first (top of the page).");return}
  if(!list.length)return;
  if(Date.now()-lock<300){$("state").textContent="Too fast: not recorded. Press again.";return}
  const r=list[i],old=ans[r.id];
  last={id:r.id,prev:old,i:i,text:d+(reason?" – "+reason:"")};
  ans[r.id]={decision:d,reason:reason||"",note:$("note").value,time:new Date().toISOString(),
    seconds:(old?old.seconds:0)+Math.min(600,Math.round((Date.now()-shown)/1000))};
  store(r.id);if(!PRACTICE&&i<list.length-1)i++;show();
}
function cell(v){v=String(v??"");if(/^[=+@\t\r]/.test(v))v="'"+v;return '"'+v.replace(/"/g,'""')+'"'}
function parseCSV(t){const rows=[];let row=[],f="",q=false;
  for(let k=0;k<t.length;k++){const c=t[k];
    if(q){if(c=='"'){if(t[k+1]=='"'){f+='"';k++}else q=false}else f+=c}
    else if(c=='"')q=true;else if(c==","){row.push(f);f=""}else if(c=="\n"){row.push(f.replace(/\r$/,""));rows.push(row);row=[];f=""}else f+=c}
  if(f||row.length){row.push(f);rows.push(row)}
  const head=rows.shift()||[];return rows.map(r=>Object.fromEntries(head.map((h,k)=>[h,r[k]])))}
function exportCSV(){
  ans=Object.assign({},ans,PRACTICE?{}:read());
  if(!list.some(r=>ans[r.id])){alert("Nothing to save. Check that your name is typed exactly as before.");return}
  const h=["batch","record_id","source","decision","reason","note","reviewer","role","time_utc","seconds"];
  const rows=list.filter(r=>ans[r.id]).map(r=>{const a=ans[r.id];return [BATCH,r.id,r.source,a.decision,a.reason,a.note,$("who").value.trim(),$("role").value,a.time,a.seconds]});
  const blob=new Blob([[h,...rows].map(r=>r.map(cell).join(",")).join("\n")+"\n"],{type:"text/csv"});
  const u=URL.createObjectURL(blob),a=document.createElement("a");a.href=u;
  a.download=`HF14_${BATCH}_${$("role").value}_${$("who").value.trim().replace(/\W+/g,"-")}.csv`;
  document.body.appendChild(a);a.click();a.remove();URL.revokeObjectURL(u);
  warn(`Download started: ${a.download} (${rows.length} of ${list.length} records${rows.length<list.length?", not finished yet":""}). Check your Downloads folder, then send it to the study coordinator.`,true);
}
document.addEventListener("click",e=>{const b=e.target.closest("button");if(b&&e.detail)b.blur()},true);
document.addEventListener("keydown",e=>{if(e.repeat&&e.target.tagName==="BUTTON")e.preventDefault()},true);
$("warn").onclick=()=>warn("");
document.querySelectorAll(".big button").forEach(b=>b.onclick=e=>{if(e.detail<2)decide(b.dataset.d)});
$("prev").onclick=()=>{if(i>0){last=null;i--;show()}};$("next").onclick=()=>{if(i<list.length-1){last=null;i++;show()}};
document.addEventListener("keydown",e=>{if(e.key==="Escape")$("more").open=false});
$("todo").onclick=()=>{$("more").open=false;last=null;const n=list.findIndex(r=>!ans[r.id]);if(n<0)alert("All records here are answered. Press Save my answers.");else{i=n;show()}};
$("export").onclick=exportCSV;$("who").onchange=()=>{warn("");try{localStorage.setItem("hf14v2:name",$("who").value.trim())}catch(e){}load();$("who").blur();lock=0;
  const mine=$("who").value.trim().toLowerCase(),pre=["hf14v2",BATCH,$("role").value,""].join(":");
  try{const others=Object.keys(localStorage).filter(k=>k.startsWith(pre)&&k!==pre+mine&&k!==pre).map(k=>k.slice(pre.length));
    if(mine&&!Object.keys(ans).length&&others.length)warn(`No answers yet under this name. Answers exist under: ${others.join(", ")}. Check the spelling.`)}catch(e){}};
$("note").oninput=()=>{const r=list[i];if(!r)return;drafts[r.id]=$("note").value;if(ans[r.id]){ans[r.id].note=$("note").value;store(r.id)}};
$("note").addEventListener("keydown",e=>{if(e.key==="Enter"||e.key==="Escape")e.target.blur()});
$("who").addEventListener("keydown",e=>{if(e.key==="Enter")e.target.blur()});
$("role").onchange=()=>{$("role").blur();$("more").open=false;warn("");$("loadfirst").hidden=$("role").value!=="second";list=$("role").value==="second"?[]:ALL;i=0;load()};
$("first").onchange=async e=>{const rows=parseCSV(await e.target.files[0].text());
  const keep=new Set(rows.filter(r=>r.batch===BATCH).map(r=>r.record_id));list=ALL.filter(r=>keep.has(r.id));i=0;$("more").open=false;load();if(!list.length)warn("No records for this page in that file.")};
$("resume").onchange=async e=>{const file=e.target.files[0];if(!file)return;
  const rows=parseCSV((await file.text()).replace(/^\uFEFF/,"")).filter(r=>r.batch===BATCH);e.target.value="";
  if(!rows.length){alert("That file has no answers for this page.");return}
  const name=rows[0].reviewer.trim(),mine=$("who").value.trim();
  if(rows.some(r=>r.reviewer.trim().toLowerCase()!==name.toLowerCase()||r.role!==$("role").value||!["include","unsure","exclude"].includes(r.decision))
     ||(mine&&mine.toLowerCase()!==name.toLowerCase())){alert("Not loaded: this file belongs to another name or role, or was changed.");return}
  $("who").value=name;ans=Object.assign(read(),ans);
  for(const r of rows)if(!ans[r.record_id]||r.time_utc>ans[r.record_id].time){
    ans[r.record_id]={decision:r.decision,reason:r.reason,note:r.note,time:r.time_utc,seconds:+r.seconds||0};store(r.record_id)}
  i=Math.max(0,list.findIndex(r=>!ans[r.id]));$("more").open=false;show();warn(`Loaded ${rows.length} answers.`,true)};
document.addEventListener("keydown",e=>{if(/INPUT|SELECT/.test(e.target.tagName)||e.ctrlKey||e.metaKey||e.altKey||e.repeat)return;
  const k=e.key.toLowerCase(),rule=RULES.find(r=>String(r.n)===k);
  if(k==="i")decide("include");else if(k==="u")decide("unsure");else if(rule)decide("exclude",rule.reason);else if(k==="z")undo();
  else if(k==="arrowleft")$("prev").click();else if(k==="arrowright")$("next").click()});
if(PRACTICE)for(const e of [$("who").parentElement,$("export"),$("more")])e.style.display="none";
else $("steps").hidden=true;
document.addEventListener("toggle",draw,true);
addEventListener("scroll",draw,{passive:true});addEventListener("resize",draw);
document.querySelector("aside").addEventListener("scroll",draw,{passive:true});
if(!PRACTICE){try{$("who").value=localStorage.getItem("hf14v2:name")||""}catch(e){}}
load();
</script></body></html>"""


def embed(x):
    return json.dumps(x, ensure_ascii=False).replace("<", "\\u003c")


def page(name, records, practice=False):
    keys = ("id", "source", "url", "title", "meta", "sections") + (("answer", "why") if practice else ())
    data = [{k: r[k] for k in keys} for r in records]
    return (PAGE.replace("__CSS__", CSS).replace("__NAME__", name).replace("__RULES__", embed(RULES))
            .replace("__PRACTICE__", "true" if practice else "false").replace("__DATA__", embed(data)))


def practice_records():
    return [dict(p, source="PubMed", url="#", meta="Invented for practice. Not a real study.", sections=[["Abstract", p["text"]]])
            for p in PRACTICE]


def howto_picture(out):
    """A screenshot of the real screen showing an invented record, with three numbered steps drawn on it."""
    with tempfile.TemporaryDirectory() as tmp, sync_playwright() as p:
        example = Path(tmp) / "example.html"
        example.write_text(page("example", practice_records()[2:3]), encoding="utf-8")
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1240, "height": 700})
        pg.goto(example.resolve().as_uri())
        rec, line, big = (pg.locator(s).first.bounding_box() for s in ("#rec", "#lines path", ".big"))
        img = Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
        b.close()
    d, font = ImageDraw.Draw(img), ImageFont.truetype("arialbd.ttf", 22)
    spots = {"1": (rec["x"], rec["y"]), "2": (line["x"] + line["width"] / 2, line["y"] + line["height"] / 2), "3": (big["x"], big["y"])}
    for n, (x, y) in spots.items():
        x, y = max(x, 18), max(y, 18)
        d.ellipse([x - 17, y - 17, x + 17, y + 17], fill=(21, 101, 192), outline=(255, 255, 255), width=3)
        d.text((x, y), n, fill=(255, 255, 255), font=font, anchor="mm")
    img.save(out / "images" / "howto.png")


def start_page(out, sets):
    n = sum(c for _, c, _ in sets)
    names = {"PubMed": "journal records (PubMed)", "ClinicalTrials.gov": "trial register entries (ClinicalTrials.gov)"}
    links = "".join(f'<li><a href="{f}">Set {k}: {c} {names[src]}</a></li>' for k, (f, c, src) in enumerate(sets, 1))
    tricky = [
        ("Design, baseline, subgroup, follow-up or later analysis of a suitable trial", "Include"),
        ("Conference abstract, or a trial still running or stopped early, that fits", "Include"),
        ("Correction or retraction of a suitable trial report", "Include, and say which in the note"),
        ("Letter, meeting round-up, or pooled patient data from trials (even if called a meta-analysis)", "Unsure"),
        ("Intravenous iron compared with iron tablets", "Include"),
        ("Two intravenous doses or products compared", "Include (we record it but do not combine it)"),
        ("IV iron is not what differs between the groups: both get it alike, rescue only, or only iron levels measured", "Exclude, rule 2"),
        ("Iron only together with EPO or another drug that the other group does not get", "Exclude, rule 2"),
        ("Cost model built from published figures", "Exclude, rule 3"),
        ("Cost analysis of a randomised trial's own patients", "Unsure"),
        ("Children only", "Exclude, rule 1"),
        ("Anaemia in heart failure: include only if iron deficiency, the vein route and randomisation are all stated", "Otherwise Unsure"),
        ("Trial in another illness where heart failure patients are not ruled out", "Unsure"),
        ("Iron given, but how is not stated", "Unsure"),
        ("Removing excess iron (thalassaemia)", "Exclude, rule 2"),
    ]
    rows = "".join(f"<tr><td>{a}</td><td>{b}</td></tr>" for a, b in tricky)
    (out / "START-HERE.html").write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>IV iron screening: start here</title>
<style>body{{font:17px/1.5 Segoe UI,Arial,sans-serif;max-width:1000px;margin:16px auto;padding:0 16px}}img{{max-width:100%;border:1px solid #999}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #999;padding:5px 10px;vertical-align:top;text-align:left}}
.go{{display:inline-block;background:#1565c0;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:700}}
summary{{cursor:pointer;font-weight:700;margin-top:14px}}li{{margin:3px 0}}
mark{{background:#fff06a;box-shadow:0 2px 0 #d99a00}}mark.w{{background:#ffd0cc;box-shadow:none;text-decoration:underline wavy #c62828}}</style></head><body>
<h1>Find the trials we need</h1>
<p><b>Does iron given into a vein help adults with heart failure?</b> Read each of {n} records and press <b>Include</b>, <b>Unsure</b> or a red
<b>Exclude</b> button. Do not judge quality or results.</p>
<table><tr><th>Include: all of 1–3</th><th>Exclude: 4 or 5, or 1–3 clearly broken</th></tr>
<tr><td><b>1.</b> <b>Adults</b> with <b>heart failure</b><br><b>2.</b> <b>Iron into a vein</b><br><b>3.</b> A <b>randomised trial</b></td>
<td><b>4.</b> Review, meta-analysis, editorial or guideline<br><b>5.</b> Animals or cells only</td></tr></table>
<p><b>If in doubt, never exclude. Press Unsure.</b></p>
<img src="images/howto.png" alt="The screening screen: record on the left, rules on the right, lines joining them">
<ol><li><b>Read.</b> <mark>Yellow</mark> may meet a rule. <mark class="w">Red</mark> is a warning. The small number says which rule.</li>
<li><b>Check</b> the line to the rule. Marks can mislead or be missing.</li>
<li><b>Choose.</b> The next record opens. Wrong? Press <b>Z</b>. Keys: I, U, 1–5, Z, arrows.</li></ol>
<p>Iron deficiency not mentioned? Do not exclude for that. No summary? Judge the title; if it does not settle it, press Unsure.</p>
<p><a class="go" href="practice.html">Practise on {len(PRACTICE)} made-up records</a></p>
<h2>Then screen the real records</h2><ul>{links}</ul>
<p>Use the same name, computer and browser every time. When you stop, press <b>Save my answers</b>. When both sets are done, send both files to the
study coordinator.</p>
<p><b>Two people read everything separately.</b> Do not discuss records until both have finished. Do not share this folder: it holds copyrighted
abstracts. Your saved answer file can be sent.</p>
<details><summary>Unusual record? Look here</summary><table><tr><th>You see</th><th>Answer</th></tr>{rows}</table></details>
<details><summary>For the coordinator</summary><p>Run <code>reconcile.py</code> on the four saved files. Send <code>disagreements.csv</code> (it shows no
answers) to a third person, who opens each set, chooses "I am checking disagreements" under <b>More</b>, loads it, answers those records and saves.
Run the script again with all files to get the full-text list and the flow counts.</p></details>
</body></html>""", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--known", required=True, help="studies.csv of earlier reviews' included reports (reading order only)")
    args = ap.parse_args()
    out = Path(args.out)
    (out / "images").mkdir(parents=True, exist_ok=True)
    with open(args.known, encoding="utf-8") as f:
        known = {r["report_pmid"] for r in csv.DictReader(f) if r["report_pmid"] and r["status"] == "included"}
    pubmed = ordered(pubmed_records(), known)
    registry = sorted(registry_records(), key=lambda r: (bool(GLANCE.search(r["title"])), not r["iron"], r["nct"]))
    groups = [(f"batch{n // BATCH + 1:02d}", pubmed[n:n + BATCH], "PubMed") for n in range(0, len(pubmed), BATCH)]
    groups.append(("registry", registry, "ClinicalTrials.gov"))
    sets = []
    for name, records, source in groups:
        (out / f"{name}.html").write_text(page(name, records), encoding="utf-8")
        sets.append((f"{name}.html", len(records), source))
    (out / "practice.html").write_text(page("practice", practice_records(), practice=True), encoding="utf-8")
    howto_picture(out)
    start_page(out, sets)
    print(json.dumps({"sets": [(f, c) for f, c, _ in sets]}))


if __name__ == "__main__":
    main()
