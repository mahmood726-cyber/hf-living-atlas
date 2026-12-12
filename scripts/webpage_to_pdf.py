"""Turn a saved article web page ("Save page as") into a PDF the extraction pages can show.

    python scripts/webpage_to_pdf.py PAGE.html OUT.pdf

The page is opened with scripts and network off. Its figure and table pictures are added again
at full size on their own pages, so no table is lost if the page layout hides it.
"""
import sys
import tempfile
from pathlib import Path

import pymupdf
from playwright.sync_api import sync_playwright


def main():
    source, target = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
    assets = source.with_name(source.stem + "_files")
    # article figures and tables, as the publisher names them
    pictures = sorted(assets.glob("m_*.png")) if assets.is_dir() else []
    with sync_playwright() as pw, tempfile.TemporaryDirectory() as tmp:
        browser = pw.chromium.launch()
        context = browser.new_context(java_script_enabled=False, offline=True)
        page = context.new_page()
        page.route("**/*", lambda route: route.continue_() if route.request.url.startswith("file:") else route.abort())
        page.goto(source.as_uri())
        # floating menu bars repeat on every printed page and hide text
        page.evaluate("() => { for (const e of document.querySelectorAll('body *')) "
                      "if (['fixed', 'sticky'].includes(getComputedStyle(e).position)) e.style.setProperty('display', 'none', 'important'); }")
        body = Path(tmp) / "body.pdf"
        page.pdf(path=str(body), format="A4", margin={"top": "10mm", "bottom": "10mm", "left": "8mm", "right": "8mm"})
        browser.close()
        doc = pymupdf.open(body)
        for p in pictures:
            px = pymupdf.Pixmap(str(p))
            new = doc.new_page(width=595, height=595 * px.height / px.width + 24)
            new.insert_text((10, 16), f"Figure or table picture from the saved page: {p.name.split('_')[1]}", fontsize=9)
            new.insert_image(pymupdf.Rect(0, 24, 595, new.rect.height), filename=str(p))
        doc.save(target, garbage=3, deflate=True)
        print(f"made {target.name}: {doc.page_count} pages, {len(pictures)} pictures added")
        doc.close()  # or Windows cannot remove the temporary folder


if __name__ == "__main__":
    main()
