"""Write START-HERE.html for the extraction pack: a labelled screenshot and the list of trials.

    python scripts/make_extraction_start.py OUT_DIR
"""
import base64
import html
import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

out = Path(sys.argv[1]).resolve()
info = json.loads((out / "build.json").read_text(encoding="utf-8"))
slug = next((b[1] for b in info["built"] if b[0] == "CONFIRM-HF"), info["built"][0][1])

with sync_playwright() as p:
    br = p.chromium.launch()
    pg = br.new_page(viewport={"width": 1366, "height": 700})
    pg.goto((out / f"{slug}.html").as_uri())
    pg.fill("#name", "Example Person")
    pg.click("#start")
    pg.evaluate("document.getElementById('b-trial').classList.add('collapsed')")
    box = pg.locator("#b-baseline .row input").first
    box.click()
    n, w = pg.evaluate("() => { for (let n = 0; n < D.pages.length; n++) for (const w of D.pages[n].words) if (w[4].includes('152')) return [n, w]; return [0, D.pages[0].words[50]]; }")
    pg.evaluate("([n, y]) => { const q = document.getElementById('pg' + n); document.getElementById('pages').scrollTop = q.offsetTop - document.getElementById('pages').offsetTop + y * q.offsetHeight - 330; }", [n, w[1]])
    page = pg.locator(f"#pg{n}").bounding_box()
    pg.mouse.click(page["x"] + (w[0] + w[2]) / 2 * page["width"], page["y"] + (w[1] + w[3]) / 2 * page["height"])
    pg.wait_for_timeout(500)

    def centre(sel):
        b = pg.locator(sel).first.bounding_box()
        return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2

    marks = [centre(".ring.on"), centre("#b-baseline .row.on label"), centre("#b-baseline .row.on .src"),
             centre("#pagebar button.hint"), centre("#save")]
    png = pg.screenshot()
    br.close()

W, H = 1366, 700
labels = [("A", "The number you clicked. A yellow ring marks it.", 0, 95),
          ("B", "The box it went into. The yellow line joins them. Check it and correct it if needed.", -12, 75),
          ("C", "The page it came from, filled in for you.", -10, -75),
          ("D", "Page buttons. Yellow ones mention what you are looking for.", 250, 75),
          ("E", "Press this when you stop. It downloads your file.", 150, 0)]
svg = [f'<svg viewBox="0 0 {W} {H}" style="width:100%;border:1px solid #888;font:15px Segoe UI,sans-serif">',
       f'<image href="data:image/png;base64,{base64.b64encode(png).decode()}" width="{W}" height="{H}"/>']
for (letter, _, dx, dy), (mx, my) in zip(labels, marks):
    bx, by = mx + dx, my + dy
    length = max((dx * dx + dy * dy) ** .5, 1)
    # stop the leader short of the thing itself so it stays readable
    ex, ey = mx + dx / length * 22, my + dy / length * 22
    svg.append(f'<path d="M{bx:.0f} {by:.0f}L{ex:.0f} {ey:.0f}" stroke="#f2b600" stroke-width="5"/>')
    svg.append(f'<circle cx="{bx:.0f}" cy="{by:.0f}" r="18" fill="#ffe45c" stroke="#222" stroke-width="2"/>'
               f'<text x="{bx:.0f}" y="{by + 6:.0f}" text-anchor="middle" font-size="18" font-weight="700">{letter}</text>')
svg.append("</svg>")
svg.append('<table>' + "".join(f'<tr><td><b style="background:#ffe45c;border:1px solid #222;border-radius:50%;padding:2px 9px">{x}</b></td><td>{html.escape(t)}</td></tr>' for x, t, _, _ in labels) + '</table>')

rows = "".join(f'<tr><td><a href="{s}.html">{html.escape(t)}</a></td><td>{n} pages ({html.escape(", ".join(d))})</td></tr>'
               for t, s, n, d in info["built"])
waiting = ("<p><b>Still to come</b> (papers not yet added): " + html.escape(", ".join(info["missing"])) + ".</p>") if info["missing"] else ""
(out / "START-HERE.html").write_text(f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>Data extraction: start here</title>
<style>body{{font:16px/1.5 Segoe UI,system-ui,sans-serif;max-width:1400px;margin:0 auto;padding:16px}}table{{border-collapse:collapse}}td{{border:1px solid #bbb;padding:5px 12px}}.k{{background:#fff6bf;border-left:5px solid #f2b600;padding:8px 14px;max-width:900px}}</style></head><body>
<h1>Intravenous iron in heart failure: data extraction</h1>
<div class="k">
<p><b>Work on your own.</b> Two people extract every trial separately. Do not compare until both have saved.</p>
<p>For each box: <b>1</b> click the box, <b>2</b> click the number on the page, <b>3</b> read the box and correct it.</p>
<p>For each outcome, first say <b>reported</b> or <b>not reported</b>. Never write 0 for something the paper does not give.</p>
<p>Copy numbers as printed. Do not calculate or convert. If a value comes from somewhere else (registry, a supplement you do not see here), type it and say where in the note.</p>
<p>Save one file per trial and email the files back. To continue on another computer, use <b>Open my saved file</b>.</p>
<p>These pages contain copies of journal articles. Keep them to yourself: do not forward or upload them.</p>
</div>
{"".join(svg)}
<h2>Trials</h2><table>{rows}</table>{waiting}
<p>Some trials here may turn out not to be eligible once screening is finished. Wait to be told which to do first.</p>
</body></html>""", encoding="utf-8")
print("START-HERE.html written")
