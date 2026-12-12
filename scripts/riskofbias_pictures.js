// The risk-of-bias pages reuse the pictures in the extraction pack. Find them without the reader moving files.
const PARTNAME = "HF14-extraction-part" + D.part + "of" + D.parts;
const loads = src => new Promise(done => { const i = new Image(); i.onload = () => done(true); i.onerror = () => done(false); i.src = src; });

async function findPictures() {
  const first = D.pages[0].src;
  // beside this file, or unzipped next to it (Windows "Extract all" nests the folder twice)
  const bases = ["", "../", "../../"].flatMap(up => [up + PARTNAME + "/" + PARTNAME + "/", up + PARTNAME + "/", up + "HF14-extraction/", up]);
  for (const base of ["", ...bases]) {
    if (await loads(base + first)) { D.pages.forEach(p => { p.src = base + p.src; }); showPages(); return; }
  }
  askForZip("");
}
function showPages() { buildPages(); if (ready) render(true); }

function askForZip(problem) {
  const input = el("input", {type: "file", accept: ".zip", id: "zipfile", on: {change: e => { if (e.target.files[0]) fromZip(e.target.files[0]); }}});
  const holder = $("pages"); holder.textContent = "";
  holder.append(el("div", {id: "needzip", style: "background:#fff;margin:40px auto;padding:20px;max-width:520px;border-left:6px solid #f2b600"},
    el("h3", {}, "Show the paper"),
    el("p", {}, "Choose the file " + PARTNAME + ".zip, the one from the extraction email. You do not need to unzip it or move anything."),
    input, el("p", {style: "color:#a40000"}, problem)));
}

async function fromZip(file) {
  try {
    const buf = new Uint8Array(await file.arrayBuffer()), v = new DataView(buf.buffer);
    let end = buf.length - 22;
    while (end >= 0 && v.getUint32(end, true) !== 0x06054b50) end--;
    if (end < 0) throw new Error("not a zip");
    const found = new Map();
    let at = v.getUint32(end + 16, true);
    for (let k = v.getUint16(end + 10, true); k > 0; k--) {
      const method = v.getUint16(at + 10, true), size = v.getUint32(at + 20, true), nameLen = v.getUint16(at + 28, true);
      const skip = v.getUint16(at + 30, true) + v.getUint16(at + 32, true), head = v.getUint32(at + 42, true);
      const name = new TextDecoder().decode(buf.subarray(at + 46, at + 46 + nameLen));
      const start = head + 30 + v.getUint16(head + 26, true) + v.getUint16(head + 28, true);
      const want = D.pages.find(p => name.endsWith("/" + p.src));
      if (want) found.set(want.src, {method, data: buf.subarray(start, start + size)});
      at += 46 + nameLen + skip;
    }
    if (found.size !== D.pages.length) return askForZip("That zip does not hold this trial's pictures. Choose " + PARTNAME + ".zip.");
    const urls = [];
    for (const p of D.pages) {
      const f = found.get(p.src);
      let blob = new Blob([f.data]);
      if (f.method === 8) blob = await new Response(blob.stream().pipeThrough(new DecompressionStream("deflate-raw"))).blob();
      urls.push(URL.createObjectURL(new Blob([blob], {type: "image/jpeg"})));
    }
    D.pages.forEach((p, i) => { p.src = urls[i]; });
    showPages();
  } catch (e) {
    askForZip("That file could not be read: " + e.message);
  }
}
findPictures();
