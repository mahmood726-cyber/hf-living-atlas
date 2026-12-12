"""Build the one-result-per-screen checking page (the GLP-1 'fast check' page, fed with this review's numbers).

    python scripts/build_check.py DATA.json [...] --list local/fulltext/list.json --pdfs DIR [DIR ...] --out FILE.html

DATA.json holds numbers already read from a paper, each with the words printed around it. Every number is located
on the named PDF page and circled; the script stops if the words are not there exactly once. The numbers are a
machine's reading: a person confirms or rejects each one on the page.
"""
import argparse
import base64
import hashlib
import io
import json
import re
import sys
import unicodedata
from pathlib import Path

import pymupdf
from PIL import Image, ImageDraw, ImageChops

sys.path.insert(0, str(Path(__file__).parent))
import build_extraction as B  # noqa: E402

HERE = Path(__file__).parent
WIDTH = 1300  # the whole page is rendered this wide, then cut to the part that holds the numbers
COLOURS = ["#0b66c3", "#b0175b", "#1f7a32", "#6a1b9a", "#a34a00", "#00707c", "#5d4037", "#37474f"]  # as in linklines.js


def norm(text):
    text = unicodedata.normalize("NFKC", text)
    for dash in "‐‑‒–—−":
        text = text.replace(dash, "-")
    return "".join(text.replace("·", ".").split())


def chars(page):
    """The page's printed characters in reading order, without spaces, each with its box."""
    text, boxes = [], []
    for block in page.get_text("rawdict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                for c in span["chars"]:
                    for one in norm(c["c"]):
                        text.append(one)
                        boxes.append(pymupdf.Rect(c["bbox"]) * page.rotation_matrix)
    return "".join(text), boxes


def locate(text, boxes, page, value, context, where):
    value, context = norm(value), norm(context)
    at = text.find(context)
    if at < 0:
        raise SystemExit(f"STOP: {where}: the words {context!r} are not on that page")
    if text.find(context, at + 1) >= 0:
        raise SystemExit(f"STOP: {where}: the words {context!r} appear more than once on that page")
    start = context.find(value)
    if start < 0:
        raise SystemExit(f"STOP: {where}: {value!r} is not inside {context!r}")
    mine = boxes[at + start:at + start + len(value)]
    first = [b for b in mine if abs(b.y0 - mine[0].y0) < 3]  # a phrase that wraps is marked on its first line
    r = pymupdf.Rect(first[0])
    for b in first[1:]:
        r |= b
    w, h = page.rect.width, page.rect.height
    return [r.x0 / w, r.y0 / h, r.x1 / w, r.y1 / h]


def picture(page, rects, top, wide=False):
    """The part of the page that holds the numbers, with each one highlighted and circled. Returns (uri, size, rects)."""
    zoom = WIDTH / page.rect.width
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    W, H = img.size
    if rects:
        x0, x1 = min(r[0] for r in rects), max(r[2] for r in rects)
        left, right = (0.05, 0.505) if x1 < 0.505 else (0.495, 0.95) if x0 > 0.495 else (0.05, 0.95)
        if top is not None:
            left, right = min(left, max(0, x0 - 0.02)), max(right, min(1, x1 + 0.02))
            if right - left > 0.5:
                left, right = 0.05, 0.95
        if wide:  # the row names are in the other column
            left, right = 0.05, 0.95
        upper = min(min(r[1] for r in rects) - 0.07, top if top is not None else 1)
        lower = max(r[3] for r in rects) + 0.05
        if lower - upper < 0.2:
            upper, lower = upper - (0.2 - (lower - upper)) / 2, lower + (0.2 - (lower - upper)) / 2
    else:
        left, right, upper, lower = 0.05, 0.95, 0.05, 0.6
    upper, lower = max(0, upper), min(1, lower)
    highlight = Image.new("RGB", img.size, "white")
    d = ImageDraw.Draw(highlight)
    for r in rects:
        d.rectangle((r[0] * W - 2, r[1] * H, r[2] * W + 2, r[3] * H), fill=(255, 235, 90))
    img = ImageChops.multiply(img, highlight)
    d = ImageDraw.Draw(img)
    for n, r in enumerate(rects):
        d.ellipse((r[0] * W - 9, r[1] * H - 6, r[2] * W + 9, r[3] * H + 6), outline=COLOURS[n % len(COLOURS)], width=3)
    box = (round(left * W), round(upper * H), round(right * W), round(lower * H))
    cut = img.crop(box)
    cw, ch = cut.size
    moved = [[round((r[0] * W - box[0]) / cw, 5), round((r[1] * H - box[1]) / ch, 5), round((r[2] * W - box[0]) / cw, 5), round((r[3] * H - box[1]) / ch, 5)] for r in rects]
    buf = io.BytesIO()
    cut.save(buf, "JPEG", quality=70, optimize=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode(), [cw, ch], moved


def shown(label, value):
    """What the screen says. Some PDFs store the minus sign as an unreadable character or a digit; the reader
    marks those "(minus)" and records the digits only. Show a real minus sign instead."""
    tidy = re.sub(r"\s*\(minus\)$|\s+minus$", "", label)
    if tidy != label or re.match(r"[\x00-\x1f]", value):
        value = "-" + re.sub(r"^[\x00-\x1f-]", "", value)
    return tidy, value


def rows_of(data, trial, docs, order):
    rows = []
    for card in data["cards"]:
        label, path = docs[card.get("doc", 0)]
        with pymupdf.open(path) as doc:
            page = doc[card["page"] - 1]
            text, boxes = chars(page)
            where = f"{trial['trial']} {card['id']}"
            rects = [locate(text, boxes, page, f[1], f[2], where) for f in card["fields"]]
            top = None
            if card.get("table"):
                head = norm(card["table"])
                top = locate(text, boxes, page, head, head, where)[1] - 0.01
            uri, size, moved = picture(page, rects, top, card.get("wide", False))
        pairs = [shown(f[0], f[1]) for f in card["fields"]]
        labels = [f"{a} {b}".strip() for a, b in pairs]
        if len(set(labels)) != len(labels):
            raise SystemExit(f"STOP: {where}: two boxes have the same label")
        extra = [["What", card["note"]]] if card.get("note") else []
        extra += [["Not found", x] for x in card.get("list", [])]
        fingerprint = hashlib.sha256(json.dumps([card["what"], labels, card.get("list")]).encode()).hexdigest()[:16]
        rows.append({"id": f"{trial['trial']}|{card['id']}", "trial": trial["trial"], "what": card["what"], "short": "", "sums": {}, "wording": "", "extra": extra,
                     "values": {a or b: b for a, b in pairs},
                     "shots": [{"img": uri, "size": size, "marks": [{"l": l, "b": b} for l, b in zip(labels, moved)],
                                "kind": "Journal page" if label == "paper" else "Supplement page", "url": f"https://pubmed.ncbi.nlm.nih.gov/{trial['pmid']}/",
                                "note": f"page {card['page']}; the number was found on the page by a script"}],
                     "fingerprint": fingerprint, "entries": None, "order": order, "sheet": trial["trial"], "rank": order,
                     "plantable": any("." in f[1] for f in card["fields"][:1]) or any("." in f[1] for f in card["fields"]),
                     "rec": {"say": "look", "why": ""}})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("data", nargs="+")
    ap.add_argument("--list", required=True)
    ap.add_argument("--pdfs", nargs="+", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--part", default="", help="label such as 1-of-3, used in the page title and the saved file name")
    a = ap.parse_args()
    trials = {t["trial"]: t for t in json.loads(Path(a.list).read_text(encoding="utf-8"))}
    found, _ = B.assign(list(trials.values()), a.pdfs)
    rows, sheets = [], []
    for order, path in enumerate(a.data):
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        name = data["trial"]
        mine = rows_of(data, trials[name], found[name], order)
        rows += mine
        sheets.append({"title": name, "ids": [r["id"] for r in mine]})
    payload = {"rows": rows, "sheets": sheets, "disputes": [], "questions": [], "choices": [], "exception": "", "roles": ["Data extractor"], "roster": [],
               "confirmed": "I compared this with the page shown.", "notcovered": {}, "part": a.part}
    page = (HERE / "check_template.html").read_text(encoding="utf-8")
    for token in ("/*__LINKLINES__*/", "/*__DATA__*/null"):
        if page.count(token) != 1:
            raise SystemExit(f"STOP: the template must hold {token} exactly once")
    page = page.replace("/*__LINKLINES__*/", (HERE / "linklines.js").read_text(encoding="utf-8")).replace("/*__DATA__*/null", json.dumps(payload, ensure_ascii=False).replace("</", "<\\/"))
    Path(a.out).write_text(page, encoding="utf-8", newline="\n")
    print(f"{len(rows)} cards from {len(sheets)} trial(s); {Path(a.out).stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
