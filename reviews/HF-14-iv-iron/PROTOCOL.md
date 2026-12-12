# HF-14: Intravenous iron for adults with heart failure and iron deficiency
## Protocol for a systematic review and pairwise meta-analysis

Version 1.0, 12 December 2026. Inherits master protocol 0.2 and its amendment 1. Where this document differs, the difference is listed in section 11.
Lead and guarantor: Bilaal Dar (approval of this version pending). Not independently reviewed. Registered by GitHub release, not PROSPERO or OSF.

## 1. What was known and done before this version
- No primary-study search for this review had been run.
- A search for earlier meta-analyses (100 records) had been run and 12 of 30 eligible reviews partly harvested, for a methods pilot. That harvest is unverified.
- The 2025 individual-patient-data meta-analysis (Khan et al., Nat Med, PMID 40159279; PROSPERO CRD42025635165) had been read: six trials, 7,175 patients, ejection fraction 50% or lower, at least 200 patients and 24 weeks. **Its results favour intravenous iron and are known to us.** Choices below may be influenced by that knowledge.

## 2. Question
In adults with heart failure and iron deficiency, what is the effect of being assigned to intravenous iron, compared with placebo or usual care, on heart failure hospitalisation, death, symptoms and harms?

## 3. Eligibility
| | Include | Exclude |
|---|---|---|
| Population | Adults (18 or over) with clinical heart failure and iron deficiency as the trial defined it, any ejection fraction, any care setting | No clinical heart failure; iron deficiency neither required nor measured |
| Intervention | Any intravenous iron preparation, any dose or schedule | Oral iron only; iron given only as part of a package that also differs between arms (for example iron plus an erythropoiesis-stimulating agent in one arm only) |
| Comparator | Placebo, usual care or no iron (primary comparison); oral iron (separate comparison) | Only another dose or preparation of intravenous iron (recorded, not pooled) |
| Design | Randomised parallel-group trials; cluster trials with adjusted estimates | Non-randomised, single-arm, observational; reviews; animal studies |
| Other | Any size, follow-up, language or publication status, including ongoing trials and abstracts | |

- A randomised subgroup with heart failure at baseline from a wider trial may be included if reported separately.
- Trials of anaemia in heart failure count if participants met a stated iron deficiency rule. If unclear, the record is kept for full-text reading.
- A missing item is uncertainty, never a reason to exclude at title and abstract.
- Setting strata: chronic ambulatory; hospitalised or recently worsening. Ejection fraction strata: 40% or lower; 41-49%; 50% or higher; mixed.

## 4. Outcomes
**Primary (two, Holm adjustment across them)**
1. Total (first and repeat) heart failure hospitalisations and cardiovascular death, rate ratio.
2. All-cause death, hazard ratio.

**Secondary:** time to first cardiovascular death or heart failure hospitalisation; cardiovascular death; total heart failure hospitalisations; first heart failure hospitalisation; KCCQ (overall and clinical summary kept separate) and other symptom scales; 6-minute walk distance; peak oxygen uptake; NYHA class.
**Harms:** serious adverse events; infections; hypophosphataemia; hypersensitivity reactions; discontinuation.

Time points: 12 months (within 3 months either side) and longest follow-up, reported separately. Symptoms and function also at 6 months (within 2 months).

## 5. Search
- Sources: PubMed and ClinicalTrials.gov, from inception; reference lists and included and excluded study lists of earlier reviews; regulator documents for data.
- No language, date or result restriction. No outcome terms. A design filter may set reading order but removes nothing.
- The exact queries, their testing against trials named by earlier reviews, and all counts are registered as a separate dated document before the search used for screening is frozen. Testing against known trials shows they are found; it cannot show nothing is missed.
- Embase and CENTRAL are not searched directly. The review will not claim Cochrane-standard or comprehensive search coverage.

## 6. Selection
- Title and abstract: at least one qualified person reads every record; a second reads all records the first marks include or unsure. Where two people read the same record they do so without seeing each other's answer.
- Full text: two people independently decide; a third settles disagreements. Reasons for every full-text exclusion are recorded.
- Software may order records and highlight words. It excludes nothing.
- Reported as PRISMA 2020 with PRISMA-S.

## 7. Data and risk of bias
- Two people independently extract outcome data, with the exact source location for every value; disagreements are resolved and both values kept.
- Extract also: iron deficiency definition, ferritin, transferrin saturation, haemoglobin, eGFR, preparation, cumulative dose, redosing, setting, ejection fraction, background treatment, blinding, COVID-19 handling.
- Cochrane RoB 2 per outcome, effect of assignment. INSPECT-SR trustworthiness checks for every included trial that enters a pool of five or fewer. ROB-ME for missing results. Registry outcomes are compared with published outcomes.

## 8. Analysis
- Pool only compatible estimands. Rate ratios, hazard ratios and risk ratios are never substituted for one another. The type of recurrent-event model in each trial is recorded; analyses restricted to one model type are a sensitivity analysis.
- Log scale, inverse variance, random effects with REML, modified Hartung-Knapp interval (variance factor not below 1). Sensitivity: unmodified Hartung-Knapp, Wald, Paule-Mandel, common effect.
- Report tau-squared, I-squared and Q. Prediction interval (t with k-1 degrees of freedom) when at least three trials.
- Binary harms: risk ratio and risk difference; Mantel-Haenszel or binomial models when rare. Continuous outcomes: mean difference on the same scale.
- One trial only: report it, no pooling. Incompatible results: structured narrative.
- Funnel tests only with 10 or more compatible trials.
- Absolute effects per 1,000 at 12 months at stated baseline risks. GRADE certainty, judged by people.
- Survival curves: all usable time-to-event figures are listed; reconstructed data are labelled as reconstructed and checked by two people (master section 12).

**Prespecified subgroups and sensitivity analyses** (subgroup claims only from within-trial interaction where possible): transferrin saturation below 20% or not; ferritin; setting; ejection fraction; preparation; double-blind or open; within 12 months or later; leave one out; excluding FAIR-HF and CONFIRM-HF (symptom trials); excluding high risk of bias; trials' COVID-19 sensitivity estimates.

**Reproduction benchmarks:** the six-trial pool of PMID 40159279 (12 months and full follow-up). Frequentist first; a Bayesian replication with its stated priors. Individual patient data are not held, so exact reproduction is not expected; differences are reported.

## 9. Updating and amendments
Six-monthly search update. Changes are dated, give their reason, say what results had been seen, and never remove an earlier commitment silently.

## 10. Roles and declarations
Lead and guarantor: Bilaal Dar. Affiliation, ORCID, co-reviewers, funding and conflicts of interest: not yet supplied.

## 11. Differences from master protocol 0.2
1. Primary outcomes. The master names all-cause death and **first** cardiovascular death or heart failure hospitalisation as co-primary. Here **total** hospitalisations with cardiovascular death replaces the first-event composite, which becomes secondary. Reason: module HF-14 lists the recurrent composite first and recent large trials used it. This choice was made knowing earlier results.
2. A second reader for every include or unsure record at title and abstract, added to the master's single preliminary reader.
