"""PubMed (E-utilities) and ClinicalTrials.gov v2 access, and the HF-14 query text. Standard library only."""
import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

EUTILS = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/"
CTGOV = "https://clinicaltrials.gov/api/v2/studies"


def fetch(url, data=None):
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": "hf-living-atlas-research"})
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except Exception:
            if attempt == 4:
                raise
            time.sleep(3 * (attempt + 1))


def esearch(term):
    body = urllib.parse.urlencode({"db": "pubmed", "term": term, "retmode": "json", "retmax": 9999}).encode()
    res = json.loads(fetch(EUTILS + "esearch.fcgi", body))["esearchresult"]
    time.sleep(0.4)
    if "ERROR" in res or res.get("errorlist", {}).get("phrasesnotfound") is None and "count" not in res:
        raise RuntimeError(f"PubMed error: {res}")
    count, ids = int(res["count"]), res["idlist"]
    if count != len(ids):
        raise RuntimeError(f"Incomplete id list: {len(ids)} of {count}")
    return ids, res


def efetch(ids):
    for i in range(0, len(ids), 200):
        body = urllib.parse.urlencode({"db": "pubmed", "id": ",".join(ids[i:i + 200]), "retmode": "xml"}).encode()
        raw = fetch(EUTILS + "efetch.fcgi", body)
        ET.fromstring(raw)  # fail on an HTML or truncated payload
        yield raw
        time.sleep(0.4)


def text(node):
    return re.sub(r"\s+", " ", "".join(node.itertext())).strip() if node is not None else ""


def parse(raw):
    for art in ET.fromstring(raw):
        pmid = art.findtext(".//PMID")
        abstract = []
        for a in art.findall(".//Abstract/AbstractText"):
            abstract.append([a.get("Label") or "", text(a)])
        if not abstract:
            abstract = [["", text(a)] for a in art.findall(".//BookDocument/Abstract/AbstractText")]
        year = art.findtext(".//JournalIssue/PubDate/Year") or (art.findtext(".//JournalIssue/PubDate/MedlineDate") or "")[:4]
        yield {
            "id": pmid,
            "source": "PubMed",
            "title": text(art.find(".//ArticleTitle")) or text(art.find(".//BookTitle")),
            "abstract": abstract,
            "journal": art.findtext(".//Journal/ISOAbbreviation") or "",
            "year": year,
            "pubtypes": [text(p) for p in art.findall(".//PublicationType")],
            "ncts": sorted({text(a) for a in art.findall(".//DataBank/AccessionNumberList/AccessionNumber")
                            if text(a).startswith("NCT")}),
        }


def ctgov(params):
    token, out, total = None, [], None
    while True:
        q = dict(params, pageSize=200, countTotal="true")
        if token:
            q["pageToken"] = token
        d = json.loads(fetch(CTGOV + "?" + urllib.parse.urlencode(q)))
        total = d.get("totalCount", total)
        out += d["studies"]
        token = d.get("nextPageToken")
        time.sleep(0.4)
        if not token:
            break
    if total != len(out):
        raise RuntimeError(f"Incomplete CT.gov pages: {len(out)} of {total}")
    return out


# Master protocol 0.2, module HF-14, "PubMed broad primary-study search", verbatim.
HF_MASTER = ('("Heart Failure"[Mesh] OR "heart failure"[tiab] OR "cardiac failure"[tiab] OR "cardiac insufficiency"[tiab] OR '
             '"congestive cardiac"[tiab] OR HFrEF[tiab] OR HFpEF[tiab] OR HFmrEF[tiab] OR HFimpEF[tiab] OR '
             '"left ventricular dysfunction"[tiab] OR "dilated cardiomyopathy"[tiab])')
DRUG_MASTER = ('("intravenous iron"[tiab] OR "iron deficiency"[tiab] OR "ferric carboxymaltose"[tiab] OR "ferric derisomaltose"[tiab] '
               'OR "iron isomaltoside"[tiab] OR "iron sucrose"[tiab] OR "iron dextran"[tiab])')
Q_MASTER = f"{HF_MASTER} AND {DRUG_MASTER}"

HF_V1 = ('("Heart Failure"[Mesh] OR "Ventricular Dysfunction"[Mesh] OR "Cardiomyopathies"[Mesh] OR "heart failure"[tiab] OR '
         '"cardiac failure"[tiab] OR "cardiac insufficiency"[tiab] OR "heart insufficiency"[tiab] OR "cardiac decompensation"[tiab] '
         'OR "heart decompensation"[tiab] OR "decompensated heart"[tiab] OR "congestive cardiac"[tiab] OR CHF[tiab] OR HFrEF[tiab] '
         'OR HFpEF[tiab] OR HFmrEF[tiab] OR HFimpEF[tiab] OR "ventricular dysfunction"[tiab] OR cardiomyopathy[tiab] OR '
         '"systolic dysfunction"[tiab] OR "heart failure"[ot])')
DRUG_V1 = ('("Ferric Compounds"[Mesh] OR "Ferrous Compounds"[Mesh] OR "Iron"[Mesh] OR "Iron-Dextran Complex"[Mesh] OR '
           '"Anemia, Iron-Deficiency"[Mesh] OR "Iron Deficiencies"[Mesh] OR iron[tiab] OR iron[ot] OR ferric[tiab] OR ferrous[tiab] '
           'OR ferumoxytol[tiab] OR sideropenia[tiab] OR sideropenic[tiab] OR Ferinject[tiab] OR Injectafer[tiab] OR Venofer[tiab] '
           'OR Monofer[tiab] OR Monoferric[tiab] OR Ferrlecit[tiab] OR Feraheme[tiab] OR CosmoFer[tiab] OR Diafer[tiab] OR '
           '"ferric carboxymaltose"[nm] OR "iron isomaltoside 1000"[nm])')
Q_V1 = f"{HF_V1} AND {DRUG_V1}"

CTGOV_PARAMS = {"query.cond": "Heart Failure", "query.intr": "iron OR ferric OR ferrous OR ferumoxytol OR Ferinject"}
CTGOV_PARAMS_B = {"query.term": '("heart failure" OR cardiomyopathy OR "ventricular dysfunction") AND '
                                '(iron OR ferric OR ferumoxytol)'}

# v1.0 frozen drug block: named preparations and deficiency headings, or a general iron term used in a treatment or deficiency sense.
NAMES = ('"ferric carboxymaltose"[tiab] OR "ferric derisomaltose"[tiab] OR "iron isomaltoside"[tiab] OR "iron sucrose"[tiab] OR '
         '"iron dextran"[tiab] OR "ferric gluconate"[tiab] OR "iron gluconate"[tiab] OR ferumoxytol[tiab] OR Ferinject[tiab] OR '
         'Injectafer[tiab] OR Venofer[tiab] OR Monofer[tiab] OR Monoferric[tiab] OR Ferrlecit[tiab] OR Feraheme[tiab] OR '
         'CosmoFer[tiab] OR Diafer[tiab] OR "ferric carboxymaltose"[nm] OR "iron isomaltoside 1000"[nm] OR "Iron-Dextran Complex"[Mesh] '
         'OR "Anemia, Iron-Deficiency"[Mesh] OR "Iron Deficiencies"[Mesh] OR sideropenia[tiab] OR sideropenic[tiab]')
IRON = ('"Iron"[Mesh] OR "Ferric Compounds"[Mesh] OR "Ferrous Compounds"[Mesh] OR iron[tiab] OR iron[ot] OR ferric[tiab] OR '
        'ferrous[tiab]')
SENSE = ('deficien*[tiab] OR intravenous*[tiab] OR "IV"[tiab] OR infusion*[tiab] OR injection*[tiab] OR parenteral*[tiab] OR '
         'supplement*[tiab] OR replet*[tiab] OR replacement[tiab] OR "iron therapy"[tiab] OR "iron treatment"[tiab] OR anemia[tiab] '
         'OR anaemia[tiab] OR anemic[tiab] OR anaemic[tiab] OR ferritin[tiab] OR transferrin[tiab]')
DRUG_FINAL = f"({NAMES} OR (({IRON}) AND ({SENSE})))"
Q_FINAL = f"{HF_V1} AND {DRUG_FINAL}"

# ---- version 1.1 (tight): named intravenous or deficiency wording, a trial filter, reviews and commentary removed ----
IV_V11 = ('("ferric carboxymaltose"[tiab] OR "ferric derisomaltose"[tiab] OR "iron isomaltoside"[tiab] OR "iron sucrose"[tiab] OR '
          '"iron dextran"[tiab] OR "ferric gluconate"[tiab] OR "iron gluconate"[tiab] OR ferumoxytol[tiab] OR Ferinject[tiab] OR '
          'Venofer[tiab] OR Injectafer[tiab] OR Monofer[tiab] OR Ferrlecit[tiab] OR "intravenous iron"[tiab] OR "iv iron"[tiab] OR '
          '"parenteral iron"[tiab] OR "iron deficiency"[tiab] OR "iron deficient"[tiab] OR ((iron[tiab] OR ferric[tiab]) AND '
          '(intravenous*[tiab] OR parenteral*[tiab] OR infusion*[tiab])) OR "Anemia, Iron-Deficiency"[Mesh] OR "ferric carboxymaltose"[nm])')
# PubMed precision-maximising randomised-trial filter after the Cochrane Handbook strategy, with the spelling "randomised" added
RCT_V11 = ('((randomized controlled trial[pt] OR controlled clinical trial[pt] OR randomized[tiab] OR randomised[tiab] OR placebo[tiab] OR '
           'clinical trials as topic[mesh:noexp] OR randomly[tiab] OR trial[ti]) NOT (animals[mh] NOT humans[mh]))')
NOT_REPORTS = ('((review[pt] OR meta-analysis[pt] OR editorial[pt] OR comment[pt] OR guideline[pt] OR systematic[sb]) '
               'NOT randomized controlled trial[pt])')
Q_V11 = f"{HF_V1} AND {IV_V11} AND {RCT_V11} NOT {NOT_REPORTS}"
HF_WORDS = r"heart failure|cardiac failure|HFrEF|HFpEF|HFmrEF|cardiomyopathy|ventricular (systolic )?dysfunction|cardiac insufficiency"
