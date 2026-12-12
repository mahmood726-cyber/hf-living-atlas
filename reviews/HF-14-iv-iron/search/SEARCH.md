# HF-14 search strategy, version 1.0 (12 December 2026)

Companion to protocol 1.0. Registered after query testing and before the run that produces the screening set.

## Sources
PubMed and ClinicalTrials.gov, inception to the run date. No language, date, design, result or outcome restriction.
Also: reference, included and excluded-study lists of earlier reviews, and regulator documents for data. Embase and CENTRAL are not searched.

## PubMed (run exactly as written)
```
("Heart Failure"[Mesh] OR "Ventricular Dysfunction"[Mesh] OR "Cardiomyopathies"[Mesh] OR "heart failure"[tiab] OR "cardiac failure"[tiab] OR "cardiac insufficiency"[tiab] OR "heart insufficiency"[tiab] OR "cardiac decompensation"[tiab] OR "heart decompensation"[tiab] OR "decompensated heart"[tiab] OR "congestive cardiac"[tiab] OR CHF[tiab] OR HFrEF[tiab] OR HFpEF[tiab] OR HFmrEF[tiab] OR HFimpEF[tiab] OR "ventricular dysfunction"[tiab] OR cardiomyopathy[tiab] OR "systolic dysfunction"[tiab] OR "heart failure"[ot]) AND ("ferric carboxymaltose"[tiab] OR "ferric derisomaltose"[tiab] OR "iron isomaltoside"[tiab] OR "iron sucrose"[tiab] OR "iron dextran"[tiab] OR "ferric gluconate"[tiab] OR "iron gluconate"[tiab] OR ferumoxytol[tiab] OR Ferinject[tiab] OR Injectafer[tiab] OR Venofer[tiab] OR Monofer[tiab] OR Monoferric[tiab] OR Ferrlecit[tiab] OR Feraheme[tiab] OR CosmoFer[tiab] OR Diafer[tiab] OR "ferric carboxymaltose"[nm] OR "iron isomaltoside 1000"[nm] OR "Iron-Dextran Complex"[Mesh] OR "Anemia, Iron-Deficiency"[Mesh] OR "Iron Deficiencies"[Mesh] OR sideropenia[tiab] OR sideropenic[tiab] OR (("Iron"[Mesh] OR "Ferric Compounds"[Mesh] OR "Ferrous Compounds"[Mesh] OR iron[tiab] OR iron[ot] OR ferric[tiab] OR ferrous[tiab]) AND (deficien*[tiab] OR intravenous*[tiab] OR "IV"[tiab] OR infusion*[tiab] OR injection*[tiab] OR parenteral*[tiab] OR supplement*[tiab] OR replet*[tiab] OR replacement[tiab] OR "iron therapy"[tiab] OR "iron treatment"[tiab] OR anemia[tiab] OR anaemia[tiab] OR anemic[tiab] OR anaemic[tiab] OR ferritin[tiab] OR transferrin[tiab])))
```

## ClinicalTrials.gov API v2 (union of both, all statuses)
```
query.cond = Heart Failure
query.intr = iron OR ferric OR ferrous OR ferumoxytol OR Ferinject
```
```
query.term = ("heart failure" OR cardiomyopathy OR "ventricular dysfunction") AND (iron OR ferric OR ferumoxytol)
```

## Where it came from
| Source | What was taken |
|---|---|
| Master protocol 0.2, module HF-14 | Heart failure words and preparation names (its draft query is the baseline below) |
| Review PMID 43003473 (PROSPERO CRD420261355349), Ovid strategy | MeSH iron headings, brand names, wider heart failure terms (cardiomyopathy, ventricular dysfunction, decompensation). Its requirement for an intravenous word was **not** taken |
| Khan et al., PMID 40159279 (CRD42025635165) | Eligibility and outcomes. Its search table is in a supplement that we did not retrieve |
| Other earlier reviews harvested in part | Included-trial lists, used to test retrieval |
| Screening pilot in the earlier cardiology screener project | Do not add a third narrowing concept (population, outcome, design): in its tests such blocks caused missed trials |

## Testing done before registration (all on 12 December 2026)
Reference set: 31 PubMed reports of heart failure trials listed as included by the harvested earlier reviews.

| Query | Records | Reference reports found |
|---|---|---|
| Master draft HF-14 query, verbatim | 1,467 | 31 of 31 |
| Broadest version (any iron term, no second condition) | 5,345 | 31 of 31 |
| **Version 1.0 (frozen)** | 3,230 | 31 of 31 |

- Version 1.0 contains every record of the master draft query.
- The broadest version's extra records were sampled by title (trial-like records with iron in the title or an intravenous word, 77): no heart failure intravenous iron trial was seen. It was rejected for the reading cost.
- The same was done for version 1.0 against the master draft (147 trial-like extra records, titles read by the software agent): no heart failure intravenous iron trial was seen.
- Nine reports from one review of iron-deficiency anaemia of any cause were not found by any version; they are not heart failure trials and are not in the reference set.

**Limits.** The reference set was also used to build the query, so 31 of 31 is not a measure of sensitivity. No held-out set. No information specialist has reviewed this strategy (PRESS review not done). Title sampling is not full screening.

## Reading order (nothing is excluded)
1. Reports of trials that earlier reviews included.
2. Records found by the master draft query that look like trials (publication type, or "random" or "placebo" in title or abstract).
3. Other records found by the master draft query.
4. Other trial-like records.
5. Everything else.
ClinicalTrials.gov records are read as their own set. The order is not shown to reviewers.
