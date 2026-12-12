"""Build the HF-14 title/abstract screening pack: record text on the left, the rules on the right, lines joining marked words to rules.
Input: local/raw (from tight_set.py). Output folder holds abstracts, so it is never committed.
Usage: python scripts/build_screening.py OUTPUT_DIR --known studies.csv"""
import argparse
import csv
import io
import json
import re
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


def pubmed_records():
    out = []
    for r in json.loads((RAW / "pubmed_v11.json").read_text(encoding="utf-8")):
        meta = " · ".join(x for x in (r["journal"], r["year"], ", ".join(r["pubtypes"]), ", ".join(r["ncts"])) if x)
        out.append({"id": r["id"], "source": "PubMed", "title": r["title"] or "(no title)", "meta": meta,
                    "sections": [[h, clean(t)] for h, t in r["abstract"]], "url": f"https://pubmed.ncbi.nlm.nih.gov/{r['id']}/",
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
            ["Brief summary", p.get("descriptionModule", {}).get("briefSummary", "")],
            ["Arms", "\n".join(f"{a.get('type', '')}: {a.get('label', '')}. {a.get('description', '')}" for a in arms.get("armGroups", []))],
            ["Who can take part", p.get("eligibilityModule", {}).get("eligibilityCriteria", "")],
            ["Primary outcomes", "\n".join(o.get("measure", "") for o in p.get("outcomesModule", {}).get("primaryOutcomes", []))],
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
     "reason": "no heart failure", "button": "No heart failure",
     "hint": "Another illness (kidney, surgery, lung pressure, heart attack) where heart failure patients can join: Unsure.",
     "yes": r"heart failure|cardiac failure|HFrEF|HFpEF|HFmrEF|HFimpEF|\bCHF\b|cardiomyopathy|ventricular (?:systolic )?dysfunction|cardiac insufficiency",
     "warn": r"(?<!with and )(?<!with or )(?:without|no) (?:a history of )?heart failure"},
    {"n": 2, "title": "Iron into a vein", "ask": "Is iron given intravenously (drip or injection)?",
     "reason": "no intravenous iron", "button": "No intravenous iron",
     "hint": "Against oral or another IV iron counts. Exclude if both groups get IV iron alike, or it comes only with another drug (e.g. EPO).",
     "yes": r"ferric carboxymaltose|ferric derisomaltose|iron isomaltoside|iron sucrose|iron dextran|ferumoxytol|ferric gluconate|"
            r"ferinject|injectafer|venofer|monofer|\bi\.?v\.? (?:iron|ferric)|intravenous(?:ly)? iron\b|"
            r"(?<=\b(?:iron|ferric)\b[^.]{0,60})intravenous(?:ly)?|intravenous(?:ly)?(?=[^.]{0,60}\b(?:iron|ferric|ferumoxytol))",
     "warn": r"oral(?:ly)? (?:iron|ferrous|ferric)|oral iron|ferrous (?:sulph?ate|fumarate|gluconate)|sucrosomial|ferric maltol|iron overload|thalass\w+|chelat\w+"},
    {"n": 3, "title": "Randomised trial", "ask": "Were people put into groups at random?",
     "reason": "not a randomised trial", "button": "Not randomised",
     "hint": "Design or follow-up paper of a random trial: yes. “A trial is needed” is not a trial.",
     "yes": r"randomi[sz]\w*|placebo(?:[- ]controlled)?|double[- ]blind\w*|open[- ]label",
     "warn": r"retrospective\w*|observational|case reports?|case series|cohort study|cross-sectional|single[- ]arm|non-randomi[sz]ed"},
    {"n": 4, "title": "Review or opinion", "ask": "Is this a review, meta-analysis, editorial or guideline? If yes, exclude.",
     "reason": "review or opinion", "button": "It is a review or opinion",
     "hint": "Overview or advice with no patients of its own: yes. Meeting round-up of trial results: Unsure.",
     "yes": None, "warn": r"systematic review|meta-analys[ie]s|narrative review|\breview\b|editorial|guidelines?(?![- ](?:recommended|directed|based))|consensus statement"},
    {"n": 5, "title": "Animals or laboratory", "ask": "Is it only in animals or cells? If yes, exclude.",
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
.rule{background:#fff;border:2px solid #999;border-radius:8px;padding:4px 9px;margin-bottom:5px}
.rule.has-yes{border-color:#d99a00}.rule.has-warn{border-color:#c62828}.rule.has-both{border-color:#e65100;background:#fff3e0}
.rule .hint{font-size:12px;color:#333;line-height:1.25}
#warn{background:#ffe0b2;border-bottom:2px solid #e65100;padding:6px 14px;font-weight:700}
#more{position:relative}#more summary{cursor:pointer}#more>div{position:absolute;right:0;top:24px;background:#17324d;border:1px solid #fff;border-radius:6px;padding:10px;display:flex;flex-direction:column;gap:8px;width:330px}
#last{font-size:12.5px;min-height:22px}#last button{cursor:pointer}article details summary{cursor:pointer;font-size:13px;color:#1565c0;margin-top:8px}
.rule b.num{display:inline-block;background:#111;color:#fff;border-radius:50%;width:20px;height:20px;text-align:center;line-height:20px;margin-right:6px;font-size:13px}
.rule .ask{font-size:12.5px;line-height:1.3}.rule .found{font-size:12px;color:#555}
.rule button{font:600 13px Segoe UI,Arial;background:#fde0dc;border:1px solid #c62828;border-radius:6px;padding:1px 9px;cursor:pointer;margin-top:2px}
.group{font:700 12px Arial;text-transform:uppercase;margin:3px 0}
.big{display:flex;gap:6px;margin-bottom:5px}.big button{flex:1;font:700 15px Segoe UI,Arial;padding:6px 4px;border-radius:8px;cursor:pointer}
.big small{display:block;font-weight:400;font-size:11.5px}
.inc{background:#c9efd0;border:2px solid #2e7d32}.uns{background:#ffe8a3;border:2px solid #b8860b}
button.on{outline:4px solid #111}#state{font-weight:700;margin:2px 0}
#feedback{background:#e3f0ff;border:2px solid #1565c0;border-radius:8px;padding:8px 10px;margin-bottom:6px}
#lines{position:fixed;left:0;top:0;width:100vw;height:100vh;pointer-events:none;z-index:2}
#note{width:100%;font:inherit;padding:5px}
@media(max-width:900px){#more>div{position:fixed;left:8px;right:auto;top:60px}#wrap{grid-template-columns:1fr;gap:10px}aside{position:static;max-height:none}#lines{display:none}}"""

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
<a href="START-HERE.html" target="_blank">Help</a></header>
<div id="warn" hidden></div>
<div id="steps"><b>What to do:</b> follow each line from a marked word to its rule. <b>Clearly breaks a rule?</b> Press that rule's red button.
<b>Meets rules 1, 2 and 3?</b> Press Include. <b>Not sure, or not said?</b> Press Unsure.</div>
<div id="wrap"><article id="rec"></article>
<aside><div id="feedback" hidden></div>
<div class="big"><button class="inc" data-d="include">Include (I)<small>rules 1, 2, 3 all met</small></button>
<button class="uns" data-d="unsure">Unsure (U)<small>something not said</small></button></div>
<div id="last"></div><div id="state"></div><div id="rules"></div>
<input type="text" id="note" placeholder="note (optional)"> <a id="link" target="_blank" rel="noopener">Open the original record</a></aside></div>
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
function marked(parent,s,where,isRandom){let last=0;for(const m of s.matchAll(MARK)){
    const p=patterns[m.slice(1).findIndex(x=>x!==undefined)];
    if(p.kind==="warn"&&p.n>2&&(where==="body"||(p.n===3&&isRandom&&!/non-?randomi/i.test(m[0]))))continue;
    parent.append(s.slice(last,m.index));const k=el("mark",m[0],p.kind);k.dataset.rule=p.n;k.dataset.kind=p.kind;k.append(el("sup",p.n));
    parent.append(k);last=m.index+m[0].length}
  parent.append(s.slice(last))}
const key=()=>["hf14v2",BATCH,$("role").value,$("who").value.trim().toLowerCase()].join(":");
let drafts={};
function warn(msg){$("warn").textContent=msg;$("warn").hidden=!msg}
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
  const box=$("rec");box.textContent="";$("rules").textContent="";$("feedback").hidden=true;
  if(!list.length){$("count").textContent="No records to read";draw();return}
  const r=list[i],a=ans[r.id];
  const isRandom=RANDOM.test(r.title+" "+r.meta);
  const h=el("h1");marked(h,r.title,"title",isRandom);box.append(h);const m=el("div",undefined,"meta");marked(m,r.meta,"title",isRandom);box.append(m);
  for(const [head,text] of r.sections){if(!text)continue;
    // long registry parts are folded and unmarked: their words are often about who is kept out of a trial
    if(head==="Who can take part"||head==="Primary outcomes"){const d=el("details");d.append(el("summary",head+" (open if needed)"),el("p",text));box.append(d);continue}
    if(head)box.append(el("h2",head));const p=el("p");marked(p,text,"body",isRandom);box.append(p)}
  if(!r.sections.some(s=>s[1]))box.append(el("p","This record has no abstract. Judge from the title; if unsure, press Unsure."));
  let group="";
  for(const rule of RULES){
    const g=rule.n<4?"To include, all three must be met":"Exclude straight away if";
    if(g!==group){group=g;$("rules").append(el("div",g,"group"))}
    const found=[...box.querySelectorAll(`mark[data-rule="${rule.n}"]`)],yes=found.some(x=>x.dataset.kind==="yes"),warn=found.some(x=>x.dataset.kind==="warn");
    const both=rule.n===2&&yes&&warn;
    const c=el("div",undefined,"rule"+(both?" has-both":warn?" has-warn":yes?" has-yes":""));c.id="rule"+rule.n;
    const t=el("div");t.append(el("b",rule.n,"num"),el("strong",rule.title));c.append(t,el("div",rule.ask,"ask"));
    if(rule.hint)c.append(el("div",rule.hint,"hint"));
    if(both)c.append(el("div","Both vein and oral iron words here: what did the patients GET?","found"));
    else if(rule.n===1&&!yes&&r.sections.some(([h,t])=>h==="Who can take part"&&/heart failure|cardiac failure|HFpEF|HFrEF/i.test(t)))
      c.append(el("div","“Who can take part” mentions heart failure: open it before deciding.","found"));
    else if(rule.n<4&&!yes&&!warn)c.append(el("div","No word marked. Read the text; do not exclude for that alone.","found"));
    const b=el("button",`${rule.button} – exclude (${rule.n})`);b.dataset.d="exclude";b.dataset.r=rule.reason;b.onclick=e=>{if(e.detail<2)decide("exclude",rule.reason)};
    c.append(b);$("rules").append(c)}
  $("link").href=r.url;$("link").hidden=PRACTICE;$("note").value=a?a.note:drafts[r.id]||"";document.querySelector("aside").scrollTop=0;
  $("count").textContent=`Record ${i+1} of ${list.length} · ${Object.keys(ans).length} answered`;
  $("state").textContent=a?`Your answer: ${a.decision}${a.reason?" – "+a.reason:""}`:"Not answered yet";
  document.querySelectorAll("[data-d]").forEach(b=>b.classList.toggle("on",!!a&&a.decision===b.dataset.d&&(b.dataset.r||"")===a.reason));
  if(PRACTICE&&a){const given=a.decision+(a.reason?": "+a.reason:""),ok=given===r.answer;
    $("feedback").hidden=false;$("feedback").textContent=`${ok?"Correct.":"Not quite."} The answer is “${r.answer}”. ${r.why}${i<list.length-1?" Press Next.":" Practice finished."}`}
  if(!PRACTICE&&list.every(x=>ans[x.id]))$("state").textContent="All answered. Now press Save my answers.";
  if(PRACTICE&&a&&i===list.length-1){const go=el("a"," Start screening");go.href="batch01.html";$("feedback").append(go)}
  $("last").textContent="";
  if(last&&!PRACTICE){$("last").append(`Saved: ${last.text}. `);const u=el("button","Undo (Z)");u.onclick=undo;$("last").append(u)}
  document.querySelector("aside").style.top=document.querySelector("header").offsetHeight+4+"px";
  shown=Date.now();window.scrollTo(0,0);draw();
}
function undo(){if(!last)return;if(last.prev)ans[last.id]=last.prev;else delete ans[last.id];store(last.id);i=last.i;last=null;show()}
// One line per rule and colour, from the first marked word on screen to the rule box.
function draw(){
  const svg=$("lines");svg.textContent="";const art=$("rec").getBoundingClientRect(),panel=document.querySelector("aside").getBoundingClientRect();
  const floor=Math.max(document.querySelector("header").getBoundingClientRect().bottom,$("steps").getBoundingClientRect().bottom);
  const add=(tag,attrs)=>{const e=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const k in attrs)e.setAttribute(k,attrs[k]);svg.append(e)};
  let lane=0,prev=0;const used=[];
  for(const rule of RULES)for(const kind of ["yes","warn"]){
    const seen=[...$("rec").querySelectorAll(`mark[data-rule="${rule.n}"][data-kind="${kind}"]`)]
      .filter(x=>{const b=x.getClientRects()[0];return b&&b.top>floor&&b.bottom<innerHeight});
    const free=x=>used.every(u=>Math.abs(u-x.getClientRects()[0].bottom)>8), right=x=>x.getClientRects()[0].right;
    const below=x=>x.getClientRects()[0].bottom>=prev-8;
    const w=seen.sort((a,b)=>(below(b)-below(a))||(free(b)-free(a))||(a.getClientRects()[0].bottom-b.getClientRects()[0].bottom)||(right(b)-right(a)))[0];
    const card=$("rule"+rule.n);if(!w||!card)continue;const c=card.getBoundingClientRect();
    const cy=c.top+(kind==="yes"?14:32),cx=c.left-2;if(cy<panel.top||cy>Math.min(panel.bottom,innerHeight))continue;
    const b=w.getClientRects()[0],y=b.bottom+2;used.push(b.bottom);
    const gx=art.right+6+(lane++%5)*7,col=kind==="yes"?"#d99a00":"#c62828";
    prev=b.bottom;
    add("line",{x1:b.right-4,y1:y,x2:art.right,y2:y,stroke:col,"stroke-width":1,opacity:.45,"stroke-dasharray":kind==="yes"?"none":"5 3"});
    add("path",{d:`M ${art.right} ${y} L ${gx} ${y} C ${gx+25} ${y}, ${cx-30} ${cy}, ${cx} ${cy}`,fill:"none",stroke:col,"stroke-width":2.5,
      "stroke-dasharray":kind==="yes"?"none":"7 4","data-rule":rule.n});
    add("circle",{cx:cx,cy:cy,r:4.5,fill:col});
  }
}
function decide(d,reason){
  if(!PRACTICE&&!$("who").value.trim()){alert("Type your name first (top of the page).");return}
  if(!list.length||Date.now()-shown<300)return;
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
  warn(`Saved ${a.download}: ${rows.length} of ${list.length} records${rows.length<list.length?" (not finished yet)":""}. Send this file to the study coordinator.`);
}
document.addEventListener("click",e=>{const b=e.target.closest("button");if(b)b.blur()},true);
document.querySelectorAll(".big button").forEach(b=>b.onclick=e=>{if(e.detail<2)decide(b.dataset.d)});
$("prev").onclick=()=>{if(i>0){i--;show()}};$("next").onclick=()=>{if(i<list.length-1){i++;show()}};
$("todo").onclick=()=>{const n=list.findIndex(r=>!ans[r.id]);if(n<0)alert("All records here are answered. Press Save my answers.");else{i=n;show()}};
$("export").onclick=exportCSV;$("who").onchange=()=>{warn("");try{localStorage.setItem("hf14v2:name",$("who").value.trim())}catch(e){}load();$("who").blur()};
$("note").oninput=()=>{const r=list[i];if(!r)return;drafts[r.id]=$("note").value;if(ans[r.id]){ans[r.id].note=$("note").value;store(r.id)}};
$("note").addEventListener("keydown",e=>{if(e.key==="Enter"||e.key==="Escape")e.target.blur()});
$("who").addEventListener("keydown",e=>{if(e.key==="Enter")e.target.blur()});
$("role").onchange=()=>{$("role").blur();warn("");$("loadfirst").hidden=$("role").value!=="second";list=$("role").value==="second"?[]:ALL;i=0;load()};
$("first").onchange=async e=>{const rows=parseCSV(await e.target.files[0].text());
  const keep=new Set(rows.filter(r=>r.batch===BATCH).map(r=>r.record_id));list=ALL.filter(r=>keep.has(r.id));i=0;load()};
$("resume").onchange=async e=>{const file=e.target.files[0];if(!file)return;
  const rows=parseCSV((await file.text()).replace(/^\uFEFF/,"")).filter(r=>r.batch===BATCH);e.target.value="";
  if(!rows.length){alert("That file has no answers for this page.");return}
  const name=rows[0].reviewer.trim(),mine=$("who").value.trim();
  if(rows.some(r=>r.reviewer.trim().toLowerCase()!==name.toLowerCase()||r.role!==$("role").value||!["include","unsure","exclude"].includes(r.decision))
     ||(mine&&mine.toLowerCase()!==name.toLowerCase())){alert("Not loaded: this file belongs to another name or role, or was changed.");return}
  $("who").value=name;ans=Object.assign(read(),ans);
  for(const r of rows)if(!ans[r.record_id]||r.time_utc>ans[r.record_id].time){
    ans[r.record_id]={decision:r.decision,reason:r.reason,note:r.note,time:r.time_utc,seconds:+r.seconds||0};store(r.record_id)}
  i=Math.max(0,list.findIndex(r=>!ans[r.id]));show()};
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
    """A real screenshot of the screen with three numbered steps drawn on it."""
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1240, "height": 700})
        pg.goto((out / "practice.html").resolve().as_uri())
        boxes = {n: pg.locator(s).bounding_box() for n, s in (("1", "#rec"), ("2", "#rule1"), ("3", ".big"))}
        img = Image.open(io.BytesIO(pg.screenshot())).convert("RGB")
        b.close()
    d, font = ImageDraw.Draw(img), ImageFont.truetype("arialbd.ttf", 22)
    for n, box in boxes.items():
        x, y = max(box["x"] + (box["width"] if n == "2" else 0), 18), max(box["y"], 18)
        d.ellipse([x - 17, y - 17, x + 17, y + 17], fill=(21, 101, 192), outline=(255, 255, 255), width=3)
        d.text((x, y), n, fill=(255, 255, 255), font=font, anchor="mm")
    img.save(out / "images" / "howto.png")


def start_page(out, sets):
    n = sum(c for _, c, _ in sets)
    links = "".join(f'<li><a href="{f}">{f[:-5]}</a>: {c} records ({s})</li>' for f, c, s in sets)
    (out / "START-HERE.html").write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><title>Screening: start here</title>
<style>body{{font:17px/1.55 Segoe UI,Arial,sans-serif;max-width:1000px;margin:20px auto;padding:0 16px}}img{{max-width:100%;border:1px solid #999}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #999;padding:6px 10px;vertical-align:top;text-align:left}}
.go{{display:inline-block;background:#1565c0;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none;font-weight:700}}
mark{{background:#fff06a;box-shadow:0 2px 0 #d99a00}}mark.w{{background:#ffd0cc;box-shadow:0 2px 0 #c62828}}</style></head><body>
<h1>Your job: decide which records might be a trial we need</h1>
<p>We are asking: <b>does iron given into a vein help people with heart failure?</b> A computer search found {n} records.
For each one, read the title and summary and choose <b>Include</b>, <b>Unsure</b> or <b>Exclude</b>. You are not judging whether the study is good,
or what it found. Take the time you need; stop and rest whenever you like.</p>
<h2>The rules</h2>
<table><tr><th>Include only if all three can be met</th><th>Exclude straight away if</th></tr>
<tr><td><b>1.</b> The people have <b>heart failure</b><br><b>2.</b> <b>Iron into a vein</b> is given<br><b>3.</b> It is a <b>randomised trial</b></td>
<td><b>4.</b> It is a review, meta-analysis, editorial or guideline<br><b>5.</b> It is only in animals or cells</td></tr></table>
<p><b>If in doubt, never exclude. Press Unsure.</b></p>
<h2>The screen</h2><img src="images/howto.png" alt="The screening screen: record on the left, rules on the right, lines joining them">
<ol><li><b>Read the record.</b> <mark>Yellow words</mark> may meet a rule. <mark class="w">Red words</mark> are warnings. The small number says which rule.</li>
<li><b>Follow the line</b> to the rule and check it is really true. A marked word can mislead: "<i>not</i> heart failure" still contains "heart failure".
A record with no marks is not automatically wrong.</li>
<li><b>Choose.</b> Include or Unsure at the top, or the red button on the rule that is broken. Pressed the wrong one? Press <b>Z</b> to undo.</li></ol>
<p>Do not exclude because <b>iron deficiency</b> is not mentioned. That is checked later from the full paper.
A record with no summary is <b>Unsure</b> unless its title clearly breaks a rule.</p>
<p><a class="go" href="practice.html">Step A: do the {len(PRACTICE)} practice records</a></p>
<h2>Step B: screen the real records</h2><ol>{links}</ol>
<p>Type your name first, spelled the same way on both pages. Answers are kept in this browser only. When you stop, press
<b>Save my answers</b> and send the file to the study coordinator. When finished you will have sent one file for each page.
Check the name in the box is yours if you share a computer.</p>
<h2>Tricky cases</h2>
<table><tr><th>You see</th><th>Answer</th></tr>
<tr><td>Design paper, baseline paper, subgroup or follow-up of a suitable trial</td><td>Include</td></tr>
<tr><td>Conference abstract, or a trial still running, that fits</td><td>Include</td></tr>
<tr><td>Correction (erratum) to a suitable trial report</td><td>Include</td></tr>
<tr><td>Letter, meeting report or pooled patient data that may give trial results</td><td>Unsure</td></tr>
<tr><td>Intravenous iron compared with oral iron</td><td>Include</td></tr>
<tr><td>Both groups get intravenous iron alike, or it is only measured or used as rescue</td><td>Exclude, rule 2</td></tr>
<tr><td>Iron given only together with EPO or another drug the other group does not get</td><td>Exclude, rule 2</td></tr>
<tr><td>Cost or budget model with no new patients</td><td>Exclude, rule 3</td></tr>
<tr><td>Cost study using a trial's own patients</td><td>Unsure</td></tr>
<tr><td>Children only</td><td>Unsure, and write "children" in the note</td></tr>
<tr><td>Iron for anaemia in heart failure, "iron deficiency" not mentioned</td><td>Unsure</td></tr>
<tr><td>A wider trial (kidney disease, surgery) that may include people with heart failure</td><td>Unsure</td></tr>
<tr><td>Iron given, but how is not stated</td><td>Unsure</td></tr>
<tr><td>Oral iron only (tablets)</td><td>Exclude, rule 2</td></tr>
<tr><td>Two doses or two kinds of intravenous iron compared with each other</td><td>Include (listed, but not pooled)</td></tr>
<tr><td>Removing excess iron (thalassaemia)</td><td>Exclude, rule 2</td></tr></table>
<h2>Who reads what</h2><p><b>Two people each read every record</b> without seeing each other's answers. Where one excludes and the other does not,
they settle it together or ask a third person. Whoever settles opens each page, chooses "I am checking disagreements" under
<b>More</b>, loads <code>disagreements.csv</code> and answers only those records. Do not change your own first answers.</p>
<p>Keep this folder private: it contains abstracts that may be copyrighted.</p>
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
