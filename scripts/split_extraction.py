"""Split a built extraction pack into zip files small enough to email.

    python scripts/split_extraction.py PACK_DIR ZIP_DIR [--max-mb 9]

Each zip is complete on its own: a folder with START-HERE.html, some trials and their page pictures.
"""
import argparse
import json
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


def size(pack, slug):
    return sum(p.stat().st_size for p in [pack / f"{slug}.html", *(pack / "pages" / slug).glob("*.jpg")])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("pack")
    ap.add_argument("zips")
    ap.add_argument("--max-mb", type=float, default=9)
    a = ap.parse_args()
    pack, zips = Path(a.pack).resolve(), Path(a.zips).resolve()
    info = json.loads((pack / "build.json").read_text(encoding="utf-8"))
    if info["missing"]:
        sys.exit(f"STOP: the pack is not complete, missing {info['missing']}")
    limit = a.max_mb * 1024 * 1024
    room = limit - 700 * 1024  # the start page with its screenshot
    parts = []
    # first-fit in trial order, so the large trials come first
    for entry in info["built"]:
        n = size(pack, entry[1])
        if n > room:
            sys.exit(f"STOP: {entry[0]} alone is {n / 1048576:.1f} MB; rebuild with smaller pictures.")
        for part in parts:
            if part["bytes"] + n <= room:
                part["trials"].append(entry)
                part["bytes"] += n
                break
        else:
            parts.append({"trials": [entry], "bytes": n})
    zips.mkdir(parents=True, exist_ok=True)
    if any(zips.iterdir()):
        sys.exit(f"STOP: {zips} is not empty.")
    for i, part in enumerate(parts, 1):
        name = f"HF14-extraction-part{i}of{len(parts)}"
        folder = zips / name
        folder.mkdir()
        for _, slug, *_ in part["trials"]:
            shutil.copy2(pack / f"{slug}.html", folder)
            shutil.copytree(pack / "pages" / slug, folder / "pages" / slug)
        (folder / "build.json").write_text(json.dumps({"built": part["trials"], "missing": []}), encoding="utf-8")
        subprocess.run([sys.executable, str(Path(__file__).with_name("make_extraction_start.py")), str(folder)], check=True)
        target = zips / f"{name}.zip"
        with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for p in sorted(folder.rglob("*")):
                if p.is_file() and p.name != "build.json":
                    z.write(p, p.relative_to(zips))
        if target.stat().st_size > limit:
            sys.exit(f"STOP: {target.name} is over the limit.")
        print(f"{target.name}: {target.stat().st_size / 1048576:.1f} MB: {', '.join(t[0] for t in part['trials'])}")


if __name__ == "__main__":
    main()
