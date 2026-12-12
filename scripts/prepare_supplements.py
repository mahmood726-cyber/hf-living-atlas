"""Turn Word and zipped supplements into PDFs the extraction pages can show.

    python scripts/prepare_supplements.py FOLDER

Text, tables and pictures are kept in order. Page numbers are those of the converted PDF,
not of the Word file. Uses python-docx and the Playwright browser, both already installed.
"""
import base64
import html
import io
import sys
import zipfile
from pathlib import Path

import docx
from docx.table import Table
from docx.text.paragraph import Paragraph
from playwright.sync_api import sync_playwright

CSS = ("body{font:11px Arial,sans-serif;margin:0}table{border-collapse:collapse;margin:8px 0;width:100%}"
       "td{border:1px solid #666;padding:2px 4px;vertical-align:top}img{max-width:100%}p{margin:4px 0}")


def pictures(paragraph, document):
    out = []
    for blip in paragraph._p.xpath(".//*[local-name()='blip']"):
        rid = next((v for k, v in blip.attrib.items() if k.endswith("}embed")), None)
        if rid:
            part = document.part.related_parts[rid]
            out.append(f'<img src="data:{part.content_type};base64,{base64.b64encode(part.blob).decode()}">')
    return "".join(out)


def block(item, document):
    if isinstance(item, Paragraph):
        return f"<p>{html.escape(item.text)}{pictures(item, document)}</p>"
    rows = []
    for row in item.rows:
        cells, seen = [], None
        for cell in row.cells:
            if cell._tc is seen:  # merged cell repeated by the library
                continue
            seen = cell._tc
            inner = "".join(block(x, document) for x in cell.iter_inner_content())
            cells.append(f'<td colspan="{cell.grid_span}">{inner}</td>')
        rows.append("<tr>" + "".join(cells) + "</tr>")
    return "<table>" + "".join(rows) + "</table>"


def to_html(data):
    document = docx.Document(io.BytesIO(data))
    body = "".join(block(x, document) for x in document.iter_inner_content() if isinstance(x, (Paragraph, Table)))
    return f"<!DOCTYPE html><meta charset='utf-8'><style>{CSS}</style>{body}"


def main():
    folder = Path(sys.argv[1])
    jobs = []
    for p in sorted(folder.glob("*supplement*")):
        if p.suffix.lower() == ".docx":
            jobs.append((p.with_suffix(".pdf"), p.read_bytes()))
        elif p.suffix.lower() == ".zip":
            with zipfile.ZipFile(p) as z:
                for n, info in enumerate((i for i in z.infolist() if i.filename.lower().endswith(".docx")), 1):
                    jobs.append((p.with_name(f"{p.stem} part{n}.pdf"), z.read(info)))
    with sync_playwright() as pw:
        browser = pw.chromium.launch()
        # no scripts and no network: the content comes from downloaded files
        context = browser.new_context(java_script_enabled=False, offline=True)
        page = context.new_page()
        for target, data in jobs:
            page.set_content(to_html(data))
            page.pdf(path=str(target), format="A4", margin={"top": "12mm", "bottom": "12mm", "left": "10mm", "right": "10mm"})
            print("made", target.name)
        browser.close()


if __name__ == "__main__":
    main()
