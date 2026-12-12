/* Lines joining each of our values to the place on the source picture it was read from.
   Markup:  <div class="ll" data-marks='[{"l":"HR 0.87","b":[x0,y0,x1,y1]}]'><div class="ll-chips"></div><img ...></div>   (b: fractions of the picture)
   Each value sits above or below the picture; its curved line ends on its ring. Several routes are tried for every line, from both sides, and the
   arrangement is drawn that has no line crossing or touching another, none running over someone else's ring, and the least printed text under the
   lines. What could not be avoided is recorded in data-crossings, data-meet and data-over. Pointing at the picture fades the lines. */
(function () {
  'use strict';
  const COLOURS = ['#0b66c3', '#b0175b', '#1f7a32', '#6a1b9a', '#a34a00', '#00707c', '#5d4037', '#37474f'];
  const NS = 'http://www.w3.org/2000/svg';
  const css = document.createElement('style');
  css.textContent = `.ll{position:relative;display:block}.ll>img{position:relative}
  .ll-chips{position:relative;display:block;height:0}
  .ll-chip{position:absolute;white-space:nowrap;box-sizing:border-box;height:22px;line-height:18px;padding:0 7px;border:2px solid;border-radius:11px;background:#fff;color:#121212;font:600 12px/18px "Segoe UI",Arial,sans-serif;font-variant-numeric:tabular-nums;z-index:3;cursor:default}
  .ll>svg{position:absolute;left:0;top:0;overflow:visible;pointer-events:none;z-index:2}
  .ll>svg g.on path.line{stroke-width:3.4;stroke-opacity:1}.ll>svg g.dim{opacity:.15}.ll>svg{transition:opacity .12s}.ll>img:hover~svg{opacity:.16}`;
  document.head.appendChild(css);
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  const html = (img, marks) => marks && marks.length ? `<div class="ll" data-marks="${esc(JSON.stringify(marks))}"><div class="ll-chips"></div>${img}</div>` : img;

  // ---------------------------------------------------------------- geometry
  const cubic = (p0, p1, p2, p3) => Array.from({length: 17}, (_, i) => { const u = i / 16, v = 1 - u; return [0, 1].map(k => v * v * v * p0[k] + 3 * v * v * u * p1[k] + 3 * v * u * u * p2[k] + u * u * u * p3[k]); });
  function crosses(a, b, c, d) {
    const den = (b[0] - a[0]) * (d[1] - c[1]) - (b[1] - a[1]) * (d[0] - c[0]);
    if (Math.abs(den) < 1e-9) return false;
    const t = ((c[0] - a[0]) * (d[1] - c[1]) - (c[1] - a[1]) * (d[0] - c[0])) / den, u = ((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / den;
    return t > 0.001 && t < 0.999 && u > 0.001 && u < 0.999;
  }
  // does the segment run through the inside of the box?
  function through(a, b, r) {
    const x0 = r[0] + 1.5, y0 = r[1] + 1.5, x1 = r[2] - 1.5, y1 = r[3] - 1.5;
    if (x1 <= x0 || y1 <= y0) return false;
    for (let i = 0; i <= 12; i++) { const x = a[0] + (b[0] - a[0]) * i / 12, y = a[1] + (b[1] - a[1]) * i / 12; if (x > x0 && x < x1 && y > y0 && y < y1) return true; }
    return false;
  }
  // rings that sit above one another form a column, which one trunk line can serve
  function columns(anchors) {
    const out = [];
    for (const a of [...anchors].sort((p, q) => p[0] - q[0])) {
      const col = out.find(c => a[0] < c.x1 - 2 && a[2] > c.x0 + 2);
      if (col) { col.items.push(a); col.x0 = Math.min(col.x0, a[0]); col.x1 = Math.max(col.x1, a[2]); } else out.push({x0: a[0], x1: a[2], items: [a]});
    }
    out.forEach(c => c.items.sort((p, q) => p[1] - q[1]));
    return out;
  }
  const channel = (c, mode, off) => mode === 'top' ? (c.x0 + c.x1) / 2 : mode === 'left' ? c.x0 - off : c.x1 + off;
  const targetX = (g, mode, off) => g.cols.reduce((n, c, k) => n + channel(c, mode, off[k]), 0) / g.cols.length;
  // lines that go down the same side of the same column each get a lane: the one that stops first runs nearest the numbers, so none cuts across another
  function lanes(groups, modes) {
    const off = groups.map(g => g.cols.map(() => 6));
    for (const side of ['left', 'right']) {
      const trunks = [];
      groups.forEach((g, i) => { if (modes[i] === side) g.cols.forEach((c, k) => trunks.push({i, k, x: side === 'left' ? c.x0 : c.x1, far: Math.max(...c.items.map(a => (a[1] + a[3]) / 2))})); });
      trunks.sort((a, b) => a.x - b.x);
      const shared = [];
      for (const t of trunks) { const last = shared[shared.length - 1]; if (last && t.x - last[last.length - 1].x < 14) last.push(t); else shared.push([t]); }
      for (const set of shared) {
        const edge = side === 'left' ? Math.min(...set.map(t => t.x)) : Math.max(...set.map(t => t.x));
        set.sort((a, b) => a.far - b.far).forEach((t, n) => { off[t.i][t.k] = Math.abs(edge - t.x) + 6 + 6 * n; });
      }
    }
    return off;
  }

  function place(groups, modes, width, off) {
    const order = groups.map((g, i) => i).sort((a, b) => targetX(groups[a], modes[a], off[a]) - targetX(groups[b], modes[b], off[b]));
    const total = groups.reduce((n, g) => n + g.w + 6, -6);
    const rows = Math.min(3, Math.max(1, Math.ceil(total / Math.max(width, 1))));
    const x = new Array(groups.length), row = new Array(groups.length);
    for (let r = 0; r < rows; r++) {
      const mine = order.filter((_, k) => k % rows === r);
      let edge = 0;
      for (const i of mine) { x[i] = Math.max(edge, Math.min(targetX(groups[i], modes[i], off[i]) - groups[i].w / 2, width - groups[i].w)); edge = x[i] + groups[i].w + 6; row[i] = r; }
      let right = width;
      for (const i of mine.reverse()) { x[i] = Math.max(0, Math.min(x[i], right - groups[i].w)); right = x[i] - 6; }
    }
    return {x, row, rows};
  }
  function routes(group, mode, start, top, off) {
    const lines = [], ends = [];
    for (const [k, c] of group.cols.entries()) {
      if (mode === 'top') {
        const a = c.items[0], end = [(a[0] + a[2]) / 2, a[1] - 1], bend = Math.max(14, (end[1] - start[1]) * 0.55);
        lines.push(cubic(start, [start[0], start[1] + bend], [end[0], end[1] - bend], end)); ends.push(end);
        continue;
      }
      const left = mode === 'left', chx = channel(c, mode, off[k]), first = c.items[0], mid0 = (first[1] + first[3]) / 2;
      const enter = [chx, Math.max(start[1] + 6, Math.min(top, mid0 - 8))];
      const trunk = cubic(start, [start[0], start[1] + 16], [chx, enter[1] - 16], enter);
      let last = enter;
      for (const a of c.items) {
        const mid = (a[1] + a[3]) / 2, bendAt = [chx, mid - 5], edge = [left ? a[0] - 0.5 : a[2] + 0.5, mid];
        const turn = cubic(bendAt, [chx, mid - 1], [chx + (left ? 1 : -1), mid], [left ? Math.min(chx + 5, edge[0]) : Math.max(chx - 5, edge[0]), mid]);
        lines.push([...(last === enter ? trunk : [last]), bendAt, ...turn, edge]); ends.push(edge); last = bendAt;
      }
    }
    return {lines, ends};
  }
  // how much of the picture is printed on: one byte per pixel of a reduced copy
  function inkMap(img) {
    const w = Math.min(700, img.naturalWidth), h = Math.max(1, Math.round(img.naturalHeight * w / img.naturalWidth));
    try {
      const c = document.createElement('canvas'); c.width = w; c.height = h;
      const g = c.getContext('2d', {willReadFrequently: true}); g.drawImage(img, 0, 0, w, h);
      const d = g.getImageData(0, 0, w, h).data, out = new Uint8Array(w * h);
      for (let i = 0; i < out.length; i++) out[i] = 0.3 * d[4 * i] + 0.59 * d[4 * i + 1] + 0.11 * d[4 * i + 2] < 150 ? 1 : 0;
      return {w, h, d: out};
    } catch (e) { return null; }          // a picture the page may not read: routes are then chosen on geometry alone
  }
  function arrange(groups, modes, width, top, inked) {
    const off = lanes(groups, modes), p = place(groups, modes, width, off);
    const all = groups.map((g, i) => routes(g, modes[i], [p.x[i] + g.w / 2, p.row[i] * 26 + 22], top, off[i]));
    let cross = 0, over = 0, length = 0, ink = 0;
    for (let i = 0; i < all.length; i++) for (const line of all[i].lines) for (let s = 1; s < line.length; s++) {
      const step = Math.hypot(line[s][0] - line[s - 1][0], line[s][1] - line[s - 1][1]);
      length += step;
      for (let k = 0, n = Math.ceil(step / 3); k < n; k++) ink += inked(line[s - 1][0] + (line[s][0] - line[s - 1][0]) * k / n, line[s - 1][1] + (line[s][1] - line[s - 1][1]) * k / n);
      for (let k = 0; k < groups.length; k++) for (const a of groups[k].anchors) {
        if (k === i && s === line.length - 1) continue;
        if (through(line[s - 1], line[s], a)) { over++; }
      }
      for (let j = i + 1; j < all.length; j++) for (const other of all[j].lines) for (let t = 1; t < other.length; t++) if (crosses(line[s - 1], line[s], other[t - 1], other[t])) cross++;
    }
    // two lines touching: cells of a fine grid (3 px) that more than one value passes through
    let meet = 0;
    const taken = new Map();
    all.forEach((route, i) => { for (const line of route.lines) for (let s = 1; s < line.length; s++) {
      const n = Math.ceil(Math.hypot(line[s][0] - line[s - 1][0], line[s][1] - line[s - 1][1]) / 1.5);
      for (let k = 0; k <= n; k++) {
        const cell = Math.floor((line[s - 1][0] + (line[s][0] - line[s - 1][0]) * k / (n || 1)) / 3) * 100003 + Math.floor((line[s - 1][1] + (line[s][1] - line[s - 1][1]) * k / (n || 1)) / 3);
        const who = taken.get(cell);
        if (who === undefined) taken.set(cell, i); else if (who !== i && who !== -1) { meet++; taken.set(cell, -1); }
      }
    } });
    return {p, all, cross, over, meet, ink, score: cross * 100000 + meet * 4000 + over * 3000 + ink * 14 + length + modes.filter(m => m !== 'top').length * 8};
  }
  function best(groups, width, top, inked) {
    const choices = groups.map(g => g.anchors.length === 1 ? ['top', 'left', 'right'] : ['left', 'right']);
    let result = null;
    const keep = modes => { const r = arrange(groups, modes, width, top, inked); if (!result || r.score < result.score) result = {...r, modes}; return r; };
    if (choices.reduce((n, c) => n * c.length, 1) <= 750) {
      let list = [[]];
      for (const c of choices) list = list.flatMap(m => c.map(o => [...m, o]));
      list.forEach(keep);
    } else {       // many values: improve one line at a time
      keep(choices.map(c => c[0]));
      for (let pass = 0; pass < 2; pass++) for (let i = 0; i < groups.length; i++) for (const o of choices[i]) keep(result.modes.map((m, k) => k === i ? o : m));
    }
    return result;
  }

  // ---------------------------------------------------------------- drawing
  const el = (name, at) => { const e = document.createElementNS(NS, name); for (const k in at) e.setAttribute(k, at[k]); return e; };
  function draw(box) {
    const img = box.querySelector(':scope > img'), strip = box.querySelector(':scope > .ll-chips');
    if (!img || !img.naturalWidth || !box.clientWidth || !img.clientWidth) return;
    const key = [box.clientWidth, img.clientWidth, img.clientHeight, img.naturalWidth].join('x');
    if (box.dataset.key === key) return;
    box.dataset.key = key;
    box.querySelector(':scope > svg')?.remove(); strip.textContent = ''; box.insertBefore(strip, img);
    const marks = JSON.parse(box.dataset.marks), groups = [];
    for (const m of marks) { let g = groups.find(x => x.label === m.l); if (!g) groups.push(g = {label: m.l, boxes: []}); g.boxes.push(m.b); }
    groups.forEach((g, i) => { g.colour = COLOURS[i % COLOURS.length]; g.chip = document.createElement('span'); g.chip.className = 'll-chip'; g.chip.style.borderColor = g.colour; g.chip.textContent = g.label; strip.appendChild(g.chip); g.w = Math.ceil(g.chip.getBoundingClientRect().width) + 1; });
    const width = box.clientWidth, rows = Math.min(3, Math.max(1, Math.ceil(groups.reduce((n, g) => n + g.w + 6, -6) / width))), tall = rows * 26 + 22;
    strip.style.height = tall + 'px';
    // where the picture really is inside its element (it may be letter-boxed), measured with the values above it
    let x = img.offsetLeft + img.clientLeft, y = img.offsetTop + img.clientTop, w = img.clientWidth, h = img.clientHeight;
    if (getComputedStyle(img).objectFit === 'contain') { const s = Math.min(w / img.naturalWidth, h / img.naturalHeight), rw = img.naturalWidth * s, rh = img.naturalHeight * s; x += (w - rw) / 2; y += (h - rh) / 2; w = rw; h = rh; }
    const height = box.clientHeight;
    if (!box.ink) box.ink = inkMap(img) || {w: 1, h: 1, d: [0]};
    // try the values above the picture, then below it (worked out upside down, so that one router serves both)
    let r = null, below = false;
    for (const flip of [false, true]) {
      const top = flip ? y - tall : y, turn = v => flip ? height - v : v;
      for (const g of groups) {
        g.anchors = g.boxes.map(b => { const y0 = top + b[1] * h, y1 = top + b[3] * h; return [x + b[0] * w, flip ? turn(y1) : y0, x + b[2] * w, flip ? turn(y0) : y1]; });
        g.cols = columns(g.anchors);
      }
      const inked = (px, py) => { const u = (px - x) / w, v = (turn(py) - top) / h; return u < 0 || u >= 1 || v < 0 || v >= 1 ? 0 : box.ink.d[Math.floor(v * box.ink.h) * box.ink.w + Math.floor(u * box.ink.w)]; };
      const got = best(groups, width, flip ? turn(top + h) : top, inked);
      if (!r || got.score < r.score) { r = got; below = flip; }
    }
    if (below) box.insertBefore(strip, img.nextSibling);
    const real = p => [p[0], below ? height - p[1] : p[1]];
    const svg = el('svg', {width: width, height: height, 'aria-hidden': 'true'});
    groups.forEach((g, i) => {
      g.chip.style.left = r.p.x[i] + 'px'; g.chip.style.top = (below ? tall - r.p.row[i] * 26 - 22 : r.p.row[i] * 26) + 'px';
      const set = el('g', {}), d = r.all[i].lines.map(l => 'M' + l.map(real).map(p => p[0].toFixed(1) + ' ' + p[1].toFixed(1)).join(' L'));
      d.forEach(path => set.appendChild(el('path', {d: path, class: 'line', fill: 'none', stroke: g.colour, 'stroke-width': 1.5, 'stroke-linejoin': 'round', 'stroke-linecap': 'round', 'stroke-opacity': 0.75})));
      r.all[i].ends.map(real).forEach(p => set.appendChild(el('circle', {cx: p[0], cy: p[1], r: 3, fill: g.colour})));
      svg.appendChild(set);
      g.chip.onmouseenter = () => [...svg.children].forEach(c => c.setAttribute('class', c === set ? 'on' : 'dim'));
      g.chip.onmouseleave = () => [...svg.children].forEach(c => c.removeAttribute('class'));
    });
    box.appendChild(svg);
    box.dataset.crossings = r.cross; box.dataset.over = r.over; box.dataset.meet = r.meet; box.dataset.lines = r.all.reduce((n, a) => n + a.ends.length, 0); box.dataset.ink = r.ink; box.dataset.side = below ? 'below' : 'above';
  }
  const sizes = window.ResizeObserver ? new ResizeObserver(entries => entries.forEach(e => { const b = e.target.closest('.ll'); if (b) draw(b); })) : null;
  function scan(root) {
    (root || document).querySelectorAll('.ll:not([data-bound])').forEach(box => {
      box.dataset.bound = '1';
      const img = box.querySelector(':scope > img');
      if (!img) return;
      img.addEventListener('load', () => draw(box));
      if (sizes) { sizes.observe(box); sizes.observe(img); }
      if (img.complete) draw(box);
    });
  }
  window.addEventListener('resize', () => document.querySelectorAll('.ll').forEach(draw));
  window.LinkLines = {html, scan, draw};
})();
