"""Compare two people's saved answers from the checking page(s).

    python scripts/reconcile_check.py FILE.json FILE.json [...] --out DIR

A result is agreed only when both people pressed Matches. Anything one of them marked wrong goes to
disagreements.csv with what they wrote; the script decides nothing. Results only one person has
answered go to waiting.csv. It stops on any file it cannot trust.
"""
import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path


def read(path):
    try:
        d = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        sys.exit(f"STOP: {path} cannot be read ({e}).")
    if not isinstance(d, dict) or d.get("kind") != "hf14-check" or not d.get("reviewer", "").strip() or not d.get("signoffs"):
        sys.exit(f"STOP: {path} is not a saved checking file with answers.")
    return d


def compare(files):
    answers = defaultdict(dict)  # result id -> person -> answer
    for path in files:
        d = read(path)
        who = " ".join(d["reviewer"].lower().split())
        for s in d["signoffs"]:
            held = answers[s["item_id"]].get(who)
            if held and (held["fingerprint"], held["answer"]) != (s["fingerprint"], s["answer"]) and held["signed_at"] == s["signed_at"]:
                sys.exit(f"STOP: {who} has two different answers for {s['item_id']} at the same time.")
            if not held or s["signed_at"] > held["signed_at"]:  # a later save by the same person replaces an earlier one
                answers[s["item_id"]][who] = s
    agreed, differ, waiting = [], [], []
    for item, people in sorted(answers.items()):
        trial, _, card = item.partition("|")
        if len(people) > 2:
            sys.exit(f"STOP: more than two people answered {item}.")
        if len({p["fingerprint"] for p in people.values()}) != 1:
            sys.exit(f"STOP: {item} was answered on two different versions of the page.")
        values = "; ".join(f"{k} = {v}" for k, v in next(iter(people.values()))["values"].items())
        base = dict(trial=trial, result=card, values=values)
        if any(p["answer"] != "signed off" for p in people.values()):
            differ.append(dict(base, answers=" | ".join(f"{n}: {'matches' if p['answer'] == 'signed off' else 'WRONG: ' + p['note']}" for n, p in sorted(people.items())),
                               final="", reason="", decided_by=""))
        elif len(people) == 2:
            agreed.append(dict(base, people="; ".join(sorted(people))))
        else:
            waiting.append(dict(base, answered_by=next(iter(people))))
    return agreed, differ, waiting


def write(path, rows, cols):
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        for row in rows:
            w.writerow({k: ("'" + v if str(v).startswith(("=", "+", "@", "\t", "\r")) else v) for k, v in row.items()})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    agreed, differ, waiting = compare(a.files)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    write(out / "agreed.csv", agreed, ["trial", "result", "values", "people"])
    write(out / "disagreements.csv", differ, ["trial", "result", "values", "answers", "final", "reason", "decided_by"])
    write(out / "waiting.csv", waiting, ["trial", "result", "values", "answered_by"])
    print(f"{len(agreed)} agreed by two people, {len(differ)} to settle, {len(waiting)} waiting for a second person.")


if __name__ == "__main__":
    main()
