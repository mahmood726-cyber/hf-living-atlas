"""Version 1.1 screening set = tight PubMed query + reports earlier reviews included + publications listed by the registry records
+ filtered registry records. Writes identifiers and counts to the public run folder."""
import csv
import json
import re
import sys
from pathlib import Path

from search_lib import HF_WORDS, Q_V11, efetch, esearch, parse

ROOT = Path(__file__).resolve().parent.parent
RAW = ROOT / "local" / "raw"
PUB = ROOT / "reviews" / "HF-14-iv-iron" / "search" / "run-v1.1-2026-12-12"


def keep_registry(s):
    p = s["protocolSection"]
    ident, design = p["identificationModule"], p.get("designModule", {})
    iron = json.dumps([ident, p.get("armsInterventionsModule", {})])
    hf = json.dumps([ident, p.get("conditionsModule", {}), p.get("descriptionModule", {}), p.get("outcomesModule", {})])
    return bool(re.search(r"iron|ferric|ferumoxytol|ferinject", iron, re.I) and re.search(HF_WORDS, hf, re.I)
                and design.get("studyType") == "INTERVENTIONAL"
                and design.get("designInfo", {}).get("allocation") in ("RANDOMIZED", None))


def main(studies_csv):
    if PUB.exists():
        sys.exit(f"{PUB} already exists")
    ids, _ = esearch(Q_V11)
    studies = json.loads((RAW / "ctgov.json").read_text(encoding="utf-8"))
    registry = {k: s for k, s in studies.items() if keep_registry(s)}
    with open(studies_csv, encoding="utf-8") as f:
        earlier = {r["report_pmid"] for r in csv.DictReader(f) if r["report_pmid"] and r["status"] == "included"}
    listed = {ref["pmid"] for s in registry.values() for ref in s["protocolSection"].get("referencesModule", {}).get("references", [])
              if ref.get("pmid") and ref.get("type") in ("RESULT", "DERIVED")}
    everything = sorted(set(ids) | earlier | listed, key=int)
    records = [r for raw in efetch(everything) for r in parse(raw)]
    by_id = {r["id"]: r for r in records}
    hf_iron = lambda r: all(re.search(p, r["title"] + " " + json.dumps(r["abstract"]), re.I)
                            for p in (HF_WORDS, r"\biron\b|ferric|ferumoxytol"))
    # safety-net records must themselves mention heart failure and iron (earlier reviews of other diseases cite other trials)
    extra_earlier = {p for p in earlier - set(ids) if p in by_id and hf_iron(by_id[p])}
    extra_listed = {p for p in listed - set(ids) - extra_earlier if p in by_id and hf_iron(by_id[p])}
    final = set(ids) | extra_earlier | extra_listed
    (RAW / "pubmed_v11.json").write_text(json.dumps([r for r in records if r["id"] in final], ensure_ascii=False), encoding="utf-8")
    (RAW / "ctgov_v11.json").write_text(json.dumps(registry, ensure_ascii=False), encoding="utf-8")
    PUB.mkdir(parents=True)
    write = lambda n, t: (PUB / n).write_text(t, encoding="utf-8", newline="\n")
    write("pmids.txt", "\n".join(sorted(final, key=int)) + "\n")
    write("nct_ids.txt", "\n".join(sorted(registry)) + "\n")
    counts = {"pubmed_query": len(ids), "added_from_earlier_review_lists": len(extra_earlier),
              "added_from_registry_publication_lists": len(extra_listed), "pubmed_total": len(final),
              "registry_records": len(registry), "total_to_screen": len(final) + len(registry)}
    write("run.json", json.dumps(counts, indent=2))
    print(json.dumps(counts, indent=1))


if __name__ == "__main__":
    main(sys.argv[1])
