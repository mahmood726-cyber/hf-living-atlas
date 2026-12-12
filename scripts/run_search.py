"""Run the registered HF-14 search once. Raw records (which contain abstracts) stay in local/ (not committed);
identifiers, counts and fingerprints go in the public run folder."""
import datetime
import hashlib
import json
import sys
from pathlib import Path

from search_lib import CTGOV_PARAMS, CTGOV_PARAMS_B, Q_FINAL, Q_MASTER, ctgov, efetch, esearch, parse

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "local" / "raw"
PUB = ROOT / "reviews" / "HF-14-iv-iron" / "search" / "run-2026-12-12"


def main():
    if PUB.exists():
        sys.exit(f"{PUB} already exists: a frozen run is not overwritten")
    RAW.mkdir(parents=True, exist_ok=True)
    started = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")
    ids, _ = esearch(Q_FINAL)
    master, _ = esearch(Q_MASTER)
    hashes, records = {}, []
    for n, raw in enumerate(efetch(ids)):
        name = f"pubmed_{n:03d}.xml"
        (RAW / name).write_bytes(raw)
        hashes[name] = hashlib.sha256(raw).hexdigest()
        records += parse(raw)
    got = {r["id"] for r in records}
    if got != set(ids):
        sys.exit(f"FAIL: {len(set(ids) - got)} records not returned: {sorted(set(ids) - got)[:10]}")
    a, b = ctgov(CTGOV_PARAMS), ctgov(CTGOV_PARAMS_B)
    studies = {s["protocolSection"]["identificationModule"]["nctId"]: s for s in a + b}
    blob = json.dumps(studies, sort_keys=True, ensure_ascii=False).encode()
    (RAW / "ctgov.json").write_bytes(blob)
    hashes["ctgov.json"] = hashlib.sha256(blob).hexdigest()
    (RAW / "pubmed.json").write_text(json.dumps(records, ensure_ascii=False), encoding="utf-8")
    (RAW / "master_ids.json").write_text(json.dumps(master), encoding="utf-8")
    PUB.mkdir(parents=True)
    (PUB / "pmids.txt").write_text("\n".join(sorted(ids, key=int)) + "\n", encoding="utf-8", newline="\n")
    (PUB / "nct_ids.txt").write_text("\n".join(sorted(studies)) + "\n", encoding="utf-8", newline="\n")
    linked = {n for r in records for n in r["ncts"]}
    run = {"started_utc": started, "pubmed_records": len(ids), "pubmed_records_in_master_draft_query": len(master),
           "ctgov_query_a": len(a), "ctgov_query_b": len(b), "ctgov_union": len(studies),
           "ctgov_studies_also_named_in_a_pubmed_record": len(linked & set(studies)), "raw_file_sha256": hashes}
    (PUB / "run.json").write_text(json.dumps(run, indent=2), encoding="utf-8", newline="\n")
    print(json.dumps({k: v for k, v in run.items() if k != "raw_file_sha256"}, indent=1))


if __name__ == "__main__":
    main()
