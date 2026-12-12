"""Build blank, offline data-extraction pages: the paper on the left, the form on the right.

The extractor clicks a box, then clicks the number on the page. The page number and position are
saved with the value, ringed in yellow and joined to the box by a yellow line. Nothing is
pre-filled: two people extract independently.

    python scripts/build_extraction.py --list local/fulltext/list.json --pdfs local/fulltext EXTRA_DIR --out OUT_DIR

The output holds pictures of journal pages: keep it inside the review team, never publish it.
"""
import argparse
import json
import re
import unicodedata
from pathlib import Path

import pymupdf

FORM_VERSION = "hfx1"
TIMES = ["12 months", "6 months", "longest follow-up", "other"]
TEMPLATE = Path(__file__).with_name("extraction_template.html")
PICTURE = {"width": 1400, "quality": 72}  # smaller values give a pack that can be emailed


def f(fid, label, choices=None, num=False):
    return {"id": fid, "label": label, "choices": choices, "num": num}


RATIO = [f("measure", "Kind of ratio", ["hazard ratio", "rate ratio", "risk ratio", "odds ratio", "no ratio, counts only"]),
         f("est", "Ratio", num=True), f("lo", "95% CI lower", num=True), f("hi", "95% CI upper", num=True),
         f("iron_events", "Iron: events", num=True), f("iron_n", "Iron: patients", num=True),
         f("ctl_events", "Control: events", num=True), f("ctl_n", "Control: patients", num=True),
         f("model", "Statistical model, as the paper names it")]
CONT = [f("measure", "What is reported", ["difference between groups", "change in each group", "value at this time in each group"]),
        f("est", "Difference (iron minus control)", num=True), f("lo", "95% CI lower", num=True), f("hi", "95% CI upper", num=True),
        f("iron_mean", "Iron: mean or median", num=True), f("iron_spread", "Iron: spread", num=True), f("iron_n", "Iron: patients", num=True),
        f("ctl_mean", "Control: mean or median", num=True), f("ctl_spread", "Control: spread", num=True), f("ctl_n", "Control: patients", num=True),
        f("spread_kind", "The spread is", ["SD", "SE", "95% CI", "interquartile range", "not stated"])]
HARM = [f("iron_events", "Iron: patients with it", num=True), f("iron_n", "Iron: patients in safety set", num=True),
        f("ctl_events", "Control: patients with it", num=True), f("ctl_n", "Control: patients in safety set", num=True)]


def outcome(bid, title, fields, help_, words, timed=True):
    return {"id": bid, "title": title, "kind": "outcome", "timed": timed, "fields": fields, "help": help_, "words": words}


def facts(bid, title, fields, help_, words):
    return {"id": bid, "title": title, "kind": "facts", "timed": False, "fields": fields, "help": help_, "words": words}


RATIO_HELP = ("Copy the ratio and its interval exactly as printed, with iron compared against control. "
              "Do not calculate a ratio yourself and do not turn one kind into another.")
CONT_HELP = ("Copy what is printed. Do not convert SE to SD or work out a difference yourself: "
             "enter the numbers given and say what the spread is.")
HARM_HELP = "Number of patients with at least one event, not the number of events. If only percentages are printed, leave counts empty and say so in the note."

BLOCKS = [
    facts("trial", "1. The trial", [
        f("registry", "Registry number"), f("design", "Blinding", ["double-blind", "single-blind", "open label", "open with blinded outcome assessment", "not stated"]),
        f("comparator", "Control group got", ["placebo (saline)", "usual care or no iron", "oral iron", "other"]),
        f("setting", "Setting", ["chronic outpatients", "in hospital or recently worsened", "both", "not stated"]),
        f("ef_rule", "Ejection fraction rule for entry"), f("nyha_rule", "NYHA class rule for entry"),
        f("id_rule", "Iron deficiency definition, as printed"), f("prep", "Iron preparation", ["ferric carboxymaltose", "ferric derisomaltose", "iron sucrose", "sodium ferric gluconate", "other"]),
        f("dosing", "Dosing and repeat dosing rule"), f("dose_total", "Total iron given (state mean or median)"),
        f("followup", "Follow-up (state mean or median, and unit)"), f("background", "Background heart failure treatment"),
        f("covid", "How COVID-19 was handled"), f("funding", "Funding")],
        "Methods section and the trial's flow diagram. If something is not stated, leave it empty and write 'not stated' in the note.",
        ["randomi", "double-blind", "placebo", "ferritin", "eligib", "inclusion", "funded"]),
    facts("baseline", "2. Baseline, by group", [
        f("iron_rand", "Iron: randomised", num=True), f("ctl_rand", "Control: randomised", num=True),
        f("iron_age", "Iron: age", num=True), f("ctl_age", "Control: age", num=True),
        f("iron_female", "Iron: women (%)", num=True), f("ctl_female", "Control: women (%)", num=True),
        f("iron_ef", "Iron: ejection fraction (%)", num=True), f("ctl_ef", "Control: ejection fraction (%)", num=True),
        f("iron_ferritin", "Iron: ferritin (ng/mL)", num=True), f("ctl_ferritin", "Control: ferritin (ng/mL)", num=True),
        f("iron_tsat", "Iron: transferrin saturation (%)", num=True), f("ctl_tsat", "Control: transferrin saturation (%)", num=True),
        f("iron_hb", "Iron: haemoglobin", num=True), f("ctl_hb", "Control: haemoglobin", num=True),
        f("iron_egfr", "Iron: eGFR", num=True), f("ctl_egfr", "Control: eGFR", num=True),
        f("units", "Units, and whether means or medians")],
        "Usually Table 1.", ["baseline", "characteristic", "table 1"]),
    outcome("total_hfh_cvd", "3. PRIMARY: all HF hospitalisations (first and repeat) plus cardiovascular death", RATIO,
            "Repeat admissions are counted here. " + RATIO_HELP + " Events = total events, not patients.", ["recurrent", "total hospital", "rate ratio", "total heart failure"]),
    outcome("acm", "4. PRIMARY: death from any cause", RATIO, RATIO_HELP, ["all-cause", "any cause", "mortality", "deaths"]),
    outcome("first_cvd_hfh", "5. First cardiovascular death or HF hospitalisation", RATIO,
            "Time to the FIRST event only. " + RATIO_HELP, ["time to first", "composite"]),
    outcome("cvd", "6. Cardiovascular death", RATIO, RATIO_HELP, ["cardiovascular death", "cardiovascular mortality"]),
    outcome("total_hfh", "7. All HF hospitalisations (first and repeat)", RATIO, "Without deaths. " + RATIO_HELP, ["recurrent", "total heart failure hosp"]),
    outcome("first_hfh", "8. First HF hospitalisation", RATIO, RATIO_HELP, ["first hospital", "heart failure hospital"]),
    outcome("kccq_overall", "9. KCCQ overall summary score", CONT, "Overall summary only. " + CONT_HELP, ["kccq", "kansas"]),
    outcome("kccq_clinical", "10. KCCQ clinical summary score", CONT, "Clinical summary only. " + CONT_HELP, ["clinical summary"]),
    outcome("sixmwt", "11. Six-minute walk distance (metres)", CONT, CONT_HELP, ["6-min", "six-min", "6mwt", "walk"]),
    outcome("peakvo2", "12. Peak oxygen uptake", CONT, CONT_HELP + " Give the unit in the note.", ["peak vo", "oxygen uptake", "oxygen consumption"]),
    outcome("nyha", "13. NYHA class", CONT, "Copy what is printed and describe it in the note (mean class, or proportion improved).", ["nyha"]),
    outcome("sae", "14. Harm: serious adverse events", HARM, HARM_HELP, ["serious adverse"]),
    outcome("infection", "15. Harm: infections", HARM, HARM_HELP, ["infection"]),
    outcome("hypophos", "16. Harm: low phosphate", HARM, HARM_HELP + " Note the cut-off used.", ["phosph"]),
    outcome("hypersens", "17. Harm: allergic (hypersensitivity) reactions", HARM, HARM_HELP, ["hypersensitiv", "anaphyla", "allerg"]),
    outcome("discont", "18. Harm: stopped study treatment", HARM, HARM_HELP, ["discontinu", "withdr"]),
    facts("curves", "19. Survival curves in this paper", [
        f("list", "Each time-to-event figure: page, outcome, numbers-at-risk shown or not")],
        "Only list them. Do not read values off the curves.", ["kaplan", "cumulative incidence", "no. at risk", "number at risk"]),
]


def norm(s):
    return re.sub(r"[^a-z0-9]", "", unicodedata.normalize("NFKC", s).lower())


def safe(s):
    return re.sub(r"[^A-Za-z0-9-]+", "-", s).strip("-")


def assign(trials, folders):
    """Match every PDF to a trial: by file name start, else DOI or title on its first two pages."""
    found, unmatched = {t["trial"]: [] for t in trials}, []
    seen = set()
    for folder in folders:
        for p in sorted(Path(folder).glob("*.pdf")):
            doc = pymupdf.open(p)
            head = norm("".join(doc[i].get_text() for i in range(min(2, doc.page_count))))
            digest = (doc.page_count, head[:2000], p.stat().st_size)
            doc.close()
            if digest in seen:
                continue
            seen.add(digest)
            stem = norm(p.stem)
            # longest trial name first, so "FERRIC-HF II" is not taken for "FERRIC-HF"
            hits = [t for t in sorted(trials, key=lambda t: -len(t["trial"])) if stem.startswith(norm(t["trial"]))]
            if not hits:
                hits = [t for t in trials if t["doi"] and norm(t["doi"]) in head]
            if not hits:
                hits = [t for t in trials if norm(t["title"])[:60] in head]
            if hits:
                is_main = bool(hits[0]["doi"] and norm(hits[0]["doi"]) in head or norm(hits[0]["title"])[:60] in head)
                label = "supplement" if re.search(r"supp|appendix", p.stem, re.I) or not is_main else "paper"
                found[hits[0]["trial"]].append((label, p))
            else:
                unmatched.append(p)
    for v in found.values():
        v.sort(key=lambda x: (x[0] != "paper", x[1].name))
    return found, unmatched


def keep_pages(doc, label):
    """Journal appendices often carry the whole protocol after the results: stop where it starts."""
    if label != "supplement" or doc.page_count <= 60:
        return doc.page_count
    for i in range(3, doc.page_count):
        head = " ".join(doc[i].get_text().split())[:200].lower()
        if "study protocol" in head or "clinical protocol" in head or "clinical trial protocol" in head or "this supplement contains" in head:
            return i
    return doc.page_count


def render(docs, folder):
    """Page pictures plus the words on each page with their positions (fractions of the page)."""
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("d*p*.jpg"):  # pictures left by an earlier build
        old.unlink()
    pages = []
    for d, (label, path) in enumerate(docs):
        doc = pymupdf.open(path)
        keep = keep_pages(doc, label)
        if keep < doc.page_count:
            print(f"        {path.name}: kept pages 1-{keep} of {doc.page_count}; the protocol after them is left out")
        for i, page in enumerate(doc):
            if i >= keep:
                break
            zoom = PICTURE["width"] / page.rect.width
            name = f"d{d}p{i + 1}.jpg"
            page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False).save(folder / name, jpg_quality=PICTURE["quality"])
            w, h, turn = page.rect.width, page.rect.height, page.rotation_matrix
            words = []
            for x0, y0, x1, y1, word, *_ in page.get_text("words"):
                r = pymupdf.Rect(x0, y0, x1, y1) * turn
                words.append([round(r.x0 / w, 4), round(r.y0 / h, 4), round(r.x1 / w, 4), round(r.y1 / h, 4), word])
            pages.append({"doc": label if label == "paper" else f"{label} {d}", "page": i + 1, "src": f"pages/{folder.name}/{name}",
                          "ratio": round(h / w, 4), "words": words, "text": page.get_text().lower()})
        doc.close()
    return pages


def build(trials, folders, out):
    out.mkdir(parents=True, exist_ok=True)
    found, unmatched = assign(trials, folders)
    template = TEMPLATE.read_text(encoding="utf-8")
    built, missing = [], []
    for t in trials:
        docs = found[t["trial"]]
        if not any(label == "paper" for label, _ in docs):
            missing.append(t["trial"])
            continue
        slug = safe(t["trial"])
        pages = render(docs, out / "pages" / slug)
        hints = {b["id"]: [n for n, p in enumerate(pages) if any(w in p["text"] for w in b["words"])][:10] for b in BLOCKS}
        for p in pages:
            del p["text"]
        data = {"version": FORM_VERSION, "trial": t["trial"], "slug": slug, "pmid": t["pmid"], "title": t["title"],
                "journal": t["journal"], "year": t["year"], "blocks": BLOCKS, "times": TIMES, "pages": pages, "hints": hints}
        blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
        (out / f"{slug}.html").write_text(template.replace("/*DATA*/null", blob), encoding="utf-8")
        built.append((t, slug, len(pages), [label for label, _ in docs]))
    return built, missing, unmatched


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--list", required=True)
    ap.add_argument("--pdfs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--width", type=int, default=PICTURE["width"])
    ap.add_argument("--quality", type=int, default=PICTURE["quality"])
    a = ap.parse_args()
    PICTURE.update(width=a.width, quality=a.quality)
    trials = json.loads(Path(a.list).read_text(encoding="utf-8"))
    out = Path(a.out)
    built, missing, unmatched = build(trials, a.pdfs, out)
    (out / "build.json").write_text(json.dumps({"built": [[t["trial"], s, n, d] for t, s, n, d in built], "missing": missing}, indent=1), encoding="utf-8")
    for t, slug, n, docs in built:
        print(f"built   {slug}: {n} pages from {', '.join(docs)}")
    print("waiting for the paper:", ", ".join(missing) or "none")
    for p in unmatched:
        print("NOT MATCHED to any trial:", p)


if __name__ == "__main__":
    main()
