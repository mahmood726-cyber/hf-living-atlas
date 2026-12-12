"""Merge saved screening CSV files into disagreements, the full-text reading list and the flow-diagram counts.

Give every file at once. Files saved as "I am the reader" are the independent reads; files saved as "I am checking
disagreements" settle them. Two readers are required (one with --ai, only if an approved amendment allows it).
Usage: python scripts/reconcile.py FILE.csv [FILE.csv ...] --out DIR
Writes disagreements.csv (give this to the third person: it shows no answers), disagreements_detail.csv (both answers),
and, only when every record is read and every disagreement settled, fulltext.csv and counts.json."""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "reviews" / "HF-14-iv-iron" / "search" / "run-v1.1-2026-12-12"
COLUMNS = ["batch", "record_id", "source", "decision", "reason", "note", "reviewer", "role", "time_utc", "seconds"]


def fail(msg):
    raise SystemExit("FAIL: " + msg)


def read(path, expected):
    """One saved answer file, refused as a whole if anything in it is not as the screen writes it."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            if reader.fieldnames != COLUMNS:
                fail(f"{path}: columns are not as saved by the screen (was it re-saved in a spreadsheet?). Use the original file.")
            rows = list(reader)
    except UnicodeDecodeError:
        fail(f"{path}: not UTF-8 (was it re-saved in a spreadsheet?). Use the original file.")
    for n, r in enumerate(rows, 2):
        if r["decision"] not in ("include", "unsure", "exclude") or r["role"] not in ("first", "second"):
            fail(f"{path} line {n}: decision '{r['decision']}' / role '{r['role']}' is not valid")
        if r["record_id"] not in expected or not r["reviewer"].strip():
            fail(f"{path} line {n}: unknown record or empty reviewer name")
    return rows


def newest(store, key, row):
    if key not in store or row["time_utc"] > store[key]["time_utc"]:
        store[key] = row


def write(path, header, rows):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csvs", nargs="+")
    ap.add_argument("--ai", help="AI score file, one-reader design only")
    ap.add_argument("--out", default=".")
    args = ap.parse_args()
    expected = set((RUN / "pmids.txt").read_text().split()) | set((RUN / "nct_ids.txt").read_text().split())
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for old in ("disagreements.csv", "disagreements_detail.csv", "fulltext.csv", "counts.json"):
        (out / old).unlink(missing_ok=True)  # never leave an earlier run's result looking current

    readers, settled = {}, {}
    for path in args.csvs:
        for r in read(path, expected):
            if r["role"] == "first":
                newest(readers.setdefault(r["reviewer"].strip().lower(), {}), r["record_id"], r)
            else:
                newest(settled, r["record_id"], r)
    need = 1 if args.ai else 2
    if len(readers) != need:
        fail(f"expected {need} reader name(s), found {sorted(readers)}. Check the spelling of names.")
    names = sorted(readers)
    unread = {n: len(expected - set(readers[n])) for n in names}
    done = set.intersection(*(set(v) for v in readers.values()))
    kept = [{i for i in done if readers[n][i]["decision"] != "exclude"} for n in names]
    if args.ai:
        with open(args.ai, encoding="utf-8-sig", newline="") as f:
            passed = {r["record_id"] for r in csv.DictReader(f) if int(r["score"]) >= 25}
        differ = sorted((done & passed) - kept[0])
        both_keep = kept[0]
    else:
        differ = sorted(kept[0] ^ kept[1])
        both_keep = kept[0] & kept[1]

    first = readers[names[0]]
    write(out / "disagreements.csv", ["batch", "record_id"], [[first[i]["batch"], i] for i in differ])
    write(out / "disagreements_detail.csv",
          ["batch", "record_id"] + [f"{k}_{n}" for n in names for k in ("decision", "reason", "note")],
          [[first[i]["batch"], i] + [readers[n][i][k] for n in names for k in ("decision", "reason", "note")] for i in differ])

    open_ids = [i for i in differ if i not in settled]
    complete = not any(unread.values()) and not open_ids
    report = {"records": len(expected), "unread_per_reader": unread, "disagreements": len(differ),
              "not_yet_settled": len(open_ids), "complete": complete}
    if complete:
        full = sorted(both_keep | {i for i in differ if settled[i]["decision"] != "exclude"})
        url = {"PubMed": "https://pubmed.ncbi.nlm.nih.gov/{}/", "ClinicalTrials.gov": "https://clinicaltrials.gov/study/{}"}
        write(out / "fulltext.csv", ["record_id", "source", "url"],
              [[i, first[i]["source"], url[first[i]["source"]].format(i)] for i in full])
        counts = {}
        for source in url:
            ids = {i for i in expected if first[i]["source"] == source}
            counts[source] = {"screened": len(ids), "excluded": len(ids - set(full)), "full_text": len(ids & set(full))}
        report["flow_counts"] = counts
        report["disagreements_settled_to_full_text"] = sum(i in set(full) for i in differ)
        (out / "counts.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
    if not complete:
        raise SystemExit("NOT COMPLETE: no full-text list written. Finish reading and settle every disagreement.")


if __name__ == "__main__":
    main()
