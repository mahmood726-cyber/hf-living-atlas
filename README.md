# Heart Failure Living Evidence Atlas

**Current system branding:** Ahmad Meta-analysis System (AMS). PSX is its paper-based review workflow, and Ahmad Meta is the renamed analysis engine. This naming note does not change the registered HF-14 protocol or its approval status.

Protocols for linked systematic reviews and meta-analyses of drug treatments for adult heart failure.

**Working on the intravenous iron review? [Start here: HF-14](reviews/HF-14-iv-iron/START-HERE.md).**

| Document | Version | Status |
|---|---|---|
| [Master protocol](master/heart_failure_master_protocol_v0.2.html) ([machine-readable](master/heart_failure_protocol_spec_v0.2.json)) | 0.2 | Registered here; not independently reviewed |
| [Master registration record and amendment 1](master/REGISTRATION.md) | 1 | Registered |
| [HF-14 intravenous iron: review protocol](reviews/HF-14-iv-iron/PROTOCOL.md) | 1.0 | Registered here; not independently reviewed |
| [HF-14 search strategy](reviews/HF-14-iv-iron/search/SEARCH.md) | 1.0 | Registered before the screening-set run; not peer reviewed |
| [HF-14 amendment 1: tight search and AI second screener](reviews/HF-14-iv-iron/AMENDMENT-1.md) | 1.1 | Registered before any screening |
| [HF-14 amendment 2: two people confirm AI-read data](reviews/HF-14-iv-iron/AMENDMENT-2-DRAFT.md) | draft | Not approved, not registered |
| [AI screener calibration](reviews/HF-14-iv-iron/AI_CALIBRATION.md) | 1 | Registered check not met; AI not used |

Proposed protocol lead and guarantor: Bilaal Dar (approval pending).

## Tools for reviewers (HF-14)

Offline web pages for people to screen, extract and judge risk of bias, with scripts that compare two people's answers.
The registered extraction route uses independent human extraction. A separate AI-prefilled checking tool exists but is not approved for review use.
The pages built from journal articles are not in this repository, for copyright reasons. Tool availability does not establish that a reviewer has completed any stage.

| Step | Build | Compare | Browser test |
|---|---|---|---|
| Screening | `scripts/build_screening.py` | `scripts/reconcile.py` | `tests/test_screening.py` |
| Data checking (replaces typing, if amendment 2 is approved) | `scripts/build_all_checks.sh` (`scripts/build_check.py`) | `scripts/reconcile_check.py` | `tests/test_check.py`, `tests/test_reconcile_check.py` |
| Data extraction | `scripts/build_extraction.py` | `scripts/reconcile_extraction.py` | `tests/test_extraction.py` |
| Risk of bias (RoB 2) | `scripts/build_riskofbias.py` | `scripts/reconcile_extraction.py` | `tests/test_riskofbias.py` |

The risk-of-bias pages ask domains 3 to 5 once for each of five outcome groups. The protocol says per outcome; this grouping
awaits the lead's decision and would be registered as an amendment before use.

The highlighted sentences in those pages are found by word matching; they can miss things and are not a judgement.
The plain-language explanations are ours and have not been checked by anyone else.

RoB 2 signalling questions: Higgins, Savović, Page and Sterne, 22 August 2019, https://www.riskofbias.info,
CC BY-NC-ND 4.0. That wording is not covered by the licences below. To build the pages, download the cribsheet there and
pass its path to the build script; it is not stored in this repository.

**How the dates can be checked.** Each registration is a tagged GitHub release; GitHub records when the release was published.
`SHA256SUMS.txt` gives the fingerprint of every registered file. These releases are the registration; no PROSPERO or OSF registration is planned.

Licence: CC BY 4.0 for documents, MIT for code.
