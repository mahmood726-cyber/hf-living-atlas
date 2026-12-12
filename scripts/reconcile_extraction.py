"""Compare two extractors' saved files, trial by trial.

    python scripts/reconcile_extraction.py FILE.csv FILE.csv [...] --out DIR

Writes disagreements.csv (both values, both page positions; nothing is resolved by the script)
and agreed.csv (values both entered the same). Stops on any file it cannot trust.
"""
import argparse
import csv
import re
import sys
from collections import defaultdict
from pathlib import Path

COLS = ["form", "extractor", "trial", "pmid", "block", "time", "field", "value", "doc", "page", "x", "y"]


def clean(v):
    v = " ".join(v.lstrip("'").replace("−", "-").replace("·", ".").split()).lower()
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", v):
        v = v.replace(",", "")
    if re.fullmatch(r"-?\d*\.?\d+", v):
        v = repr(float(v))
    return v


def read(path):
    with open(path, encoding="utf-8-sig", newline="") as fh:
        r = csv.DictReader(fh)
        if r.fieldnames not in (COLS, COLS + ["quote"]):
            sys.exit(f"STOP: {path} is not a saved extraction file (or was re-saved with different columns).")
        rows = list(r)
    if not rows:
        sys.exit(f"STOP: {path} is empty.")
    for k in ("form", "extractor", "trial", "pmid"):
        if len({x[k] for x in rows}) != 1:
            sys.exit(f"STOP: {path} mixes different {k} values.")
    keys = [(x["block"], x["time"], x["field"]) for x in rows]
    if len(keys) != len(set(keys)):
        sys.exit(f"STOP: {path} has the same box twice (two blocks with one time point?).")
    return rows


def compare(files):
    trials = defaultdict(dict)
    for p in files:
        rows = read(p)
        if len({read(f)[0]["form"].startswith("rob") for f in files}) != 1:
            sys.exit("STOP: compare extraction files and risk-of-bias files separately.")
        trial, who = rows[0]["trial"], " ".join(rows[0]["extractor"].lower().split())
        if who in trials[trial]:
            sys.exit(f"STOP: two files for {trial} from the same person ({who}).")
        trials[trial][who] = rows
    disagreements, agreed, waiting = [], [], []
    for trial, people in sorted(trials.items()):
        if len(people) > 2:
            sys.exit(f"STOP: more than two extractors for {trial}.")
        if len(people) < 2:
            waiting.append(trial)
            continue
        (na, a), (nb, b) = sorted(people.items())
        if a[0]["form"] != b[0]["form"]:
            sys.exit(f"STOP: {trial} was extracted on two different versions of the form.")
        ka = {(x["block"], x["time"], x["field"]): x for x in a}
        kb = {(x["block"], x["time"], x["field"]): x for x in b}
        for key in sorted(set(ka) | set(kb)):
            if key[2] == "_note":
                continue
            x, y = ka.get(key), kb.get(key)
            va, vb = clean(x["value"]) if x else "", clean(y["value"]) if y else ""
            base = dict(trial=trial, block=key[0], time=key[1], field=key[2])
            if va == vb and va:
                agreed.append(dict(base, value=x["value"], doc=x["doc"], page=x["page"], extractors=f"{na}; {nb}"))
            elif va != vb:
                disagreements.append(dict(base, extractor_a=na, value_a=x["value"] if x else "", page_a=f"{x['doc']} {x['page']}".strip() if x else "",
                                          extractor_b=nb, value_b=y["value"] if y else "", page_b=f"{y['doc']} {y['page']}".strip() if y else "",
                                          final_value="", reason="", decided_by=""))
    return disagreements, agreed, waiting


def write(path, rows, cols):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for row in rows:
            w.writerow({k: ("'" + v if str(v).startswith(("=", "+", "@")) else v) for k, v in row.items()})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    d, g, waiting = compare(a.files)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write(out / "disagreements.csv", d, ["trial", "block", "time", "field", "extractor_a", "value_a", "page_a", "extractor_b", "value_b", "page_b", "final_value", "reason", "decided_by"])
    write(out / "agreed.csv", g, ["trial", "block", "time", "field", "value", "doc", "page", "extractors"])
    print(f"{len(g)} values agree, {len(d)} disagree.")
    if waiting:
        print("Only one extractor so far for:", ", ".join(waiting))


if __name__ == "__main__":
    main()
