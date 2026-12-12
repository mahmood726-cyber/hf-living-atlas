"""Compare saved screening CSV files. Two readers: list records that one excluded and the other did not.
One reader plus --ai SCORES.csv (only if an approved amendment allows it): list records the reader excluded and the AI passed.
Usage: python scripts/reconcile.py A1.csv A2.csv B1.csv B2.csv --out DIR"""
import argparse
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RUN = ROOT / "reviews" / "HF-14-iv-iron" / "search" / "run-v1.1-2026-12-12"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("csvs", nargs="+")
    ap.add_argument("--ai", help="AI score file, one-reader design only")
    ap.add_argument("--out", default=".")
    args = ap.parse_args()
    expected = set((RUN / "pmids.txt").read_text().split()) | set((RUN / "nct_ids.txt").read_text().split())
    readers = {}
    for path in args.csvs:
        with open(path, encoding="utf-8") as f:
            for r in csv.DictReader(f):
                mine = readers.setdefault(r["reviewer"].strip().lower(), {})
                old = mine.get(r["record_id"])
                if old is None or r["time_utc"] > old["time_utc"]:
                    mine[r["record_id"]] = r
    need = 1 if args.ai else 2
    if len(readers) != need:
        raise SystemExit(f"FAIL: expected {need} reader name(s), found {sorted(readers)}")
    unread = {n: len(expected - set(v)) for n, v in readers.items()}
    kept = {n: {i for i, r in v.items() if r["decision"] != "exclude"} for n, v in readers.items()}
    both = set.intersection(*(set(v) for v in readers.values())) & expected
    if args.ai:
        with open(args.ai, encoding="utf-8") as f:
            passed = {r["record_id"] for r in csv.DictReader(f) if int(r["score"]) >= 25}
        (only,) = kept.values()
        differ = sorted((both & passed) - only)
    else:
        a, b = kept.values()
        differ = sorted(both & (a ^ b))
    any_reader = next(iter(readers.values()))
    with open(Path(args.out) / "disagreements.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["batch", "record_id"])
        w.writerows([any_reader[i]["batch"], i] for i in differ)
    print(json.dumps({"records": len(expected), "read_by_all": len(both), "unread_per_reader": unread,
                      "disagreements": len(differ), "complete": not any(unread.values())}, indent=1))


if __name__ == "__main__":
    main()
