# HF-14 amendment 1: tight search and AI second screener (protocol 1.1, search 1.1), 12 December 2026

**State of knowledge.** The version 1.0 search had been run and its records counted, and versions of the query compared against trials
already known. No person or AI had screened any record. No data had been extracted. Reason: 3,463 records was more reading than the team
can do well, and earlier reviews in this area all searched far more narrowly.

## Search 1.1 (replaces 1.0 for screening; 1.0 results are kept on record)
PubMed, exactly:
```
("Heart Failure"[Mesh] OR "Ventricular Dysfunction"[Mesh] OR "Cardiomyopathies"[Mesh] OR "heart failure"[tiab] OR "cardiac failure"[tiab] OR "cardiac insufficiency"[tiab] OR "heart insufficiency"[tiab] OR "cardiac decompensation"[tiab] OR "heart decompensation"[tiab] OR "decompensated heart"[tiab] OR "congestive cardiac"[tiab] OR CHF[tiab] OR HFrEF[tiab] OR HFpEF[tiab] OR HFmrEF[tiab] OR HFimpEF[tiab] OR "ventricular dysfunction"[tiab] OR cardiomyopathy[tiab] OR "systolic dysfunction"[tiab] OR "heart failure"[ot]) AND ("ferric carboxymaltose"[tiab] OR "ferric derisomaltose"[tiab] OR "iron isomaltoside"[tiab] OR "iron sucrose"[tiab] OR "iron dextran"[tiab] OR "ferric gluconate"[tiab] OR "iron gluconate"[tiab] OR ferumoxytol[tiab] OR Ferinject[tiab] OR Venofer[tiab] OR Injectafer[tiab] OR Monofer[tiab] OR Ferrlecit[tiab] OR "intravenous iron"[tiab] OR "iv iron"[tiab] OR "parenteral iron"[tiab] OR "iron deficiency"[tiab] OR "iron deficient"[tiab] OR ((iron[tiab] OR ferric[tiab]) AND (intravenous*[tiab] OR parenteral*[tiab] OR infusion*[tiab])) OR "Anemia, Iron-Deficiency"[Mesh] OR "ferric carboxymaltose"[nm]) AND ((randomized controlled trial[pt] OR controlled clinical trial[pt] OR randomized[tiab] OR randomised[tiab] OR placebo[tiab] OR clinical trials as topic[mesh:noexp] OR randomly[tiab] OR trial[ti]) NOT (animals[mh] NOT humans[mh])) NOT ((review[pt] OR meta-analysis[pt] OR editorial[pt] OR comment[pt] OR guideline[pt] OR systematic[sb]) NOT randomized controlled trial[pt])
```
ClinicalTrials.gov: from the 1.0 retrieval, keep studies that name iron in the title or interventions, name heart failure in title,
conditions, summary or outcomes, are interventional, and are randomised or do not state allocation.

Safety nets: (a) reports that harvested earlier reviews list as included, and (b) publications the kept registry records list as results
or derived publications, each added when the record itself mentions heart failure and iron.

The design filter follows the precision-maximising Cochrane randomised-trial filter for PubMed (not the sensitivity-maximising one),
with "randomised" added. **This trades sensitivity for workload** and contradicts master section 5, which says a trial filter may set
reading order but not remove records until validated. It is a declared deviation, approved by nobody independent yet.

### Testing
| Check | Result |
|---|---|
| Randomised trial reports listed by earlier reviews (25) | all 25 found by the query |
| Non-randomised reports in those lists (6) | not found by the query (not eligible) |
| PubMed reports naming a kept-type registry number and mentioning heart failure and iron (39) | 36 found; missed: an iron chelation trial, a narrative review, a drug meta-analysis |

Limits: the first reference set helped shape the query; there is no held-out set; known trials being found does not show none is missed.
Before the review is reported, reference lists of all included reports and earlier reviews will be checked by hand, and every trial found
only that way will be counted and reported as a miss of this search.

## Title and abstract screening (replaces protocol section 6, first bullet)
1. One qualified person reads **every** record. Nothing is removed from their list by software.
2. An AI screener reads every record independently as the second screener: Claude Sonnet 5.5 (`claude-sonnet-5-5`), prompt in
   `AI_SCREENER_PROMPT.md` (frozen text from the Synthesis Screener project), criteria = protocol sections 2 and 3, score 0-100, pass at 25 or more.
3. The person does not see AI scores before saving their answers.
4. Every record the person excludes and the AI passes is read again by a second person, who decides. Records the person includes or
   is unsure about go to full text whatever the AI says.
5. **The AI cannot exclude a record.**
6. Calibration: the AI must pass every randomised reference report in the set; if it does not, its use is dropped and a second person
   reads every record. This check is on trials known in advance and does not establish its accuracy.
7. Reported: model, prompt, date, scores, every disagreement and its outcome, and the person-AI agreement table.

Full text: still two people, independently. The review team stays responsible for every decision.

**AI reporting and limits.** This follows the direction of the Cochrane, Campbell, JBI and CEE position statement on AI (2025) and RAISE:
human accountability, oversight, declared and justified use. The RAISE documents have not been checked item by item, and no compliance is claimed.
Earlier testing of this prompt (other cardiology reviews, earlier Sonnet model) found about 98% of included studies; that is not evidence
about this model on this question. Using it as second screener instead of a second person at this stage may miss studies a second person would catch.
