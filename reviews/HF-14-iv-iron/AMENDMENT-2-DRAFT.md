# HF-14 amendment 2: data confirmed by two people instead of typed by two people (DRAFT, not registered)

**Status:** draft for the lead's decision. It has no effect until approved and published as a tagged release.
**Replaces:** protocol section 7, first bullet ("Two people independently extract outcome data").

## What is already known at the time of this change
The included trials' reports have been read by an AI to find the numbers. No person had returned any extracted data
when this draft was written (12 December 2026). The list of included trials has not yet been confirmed by screening.

## Change
1. An AI (Claude) reads each report and records the numbers it finds, with the words printed around them.
2. A script places each number on the page of the published PDF and stops if the words are not there exactly once.
3. Two people, separately, see each result beside the circled number and answer Matches or Wrong.
4. A result is used only when both answer Matches. Every Wrong is settled by the two people, or by the lead, against
   the report; the AI's value, both answers and the final value are kept.
5. A few numbers are changed on purpose on screen, differently for each person. The share caught is reported.
6. Results the AI did not find are listed for each trial; both people confirm the list or add what is missing.

## Reason
Typing every number from 20 reports was too slow and hard for the team.

## What this loses
This is **verification of machine extraction, not independent double extraction**. A person shown a number is more
likely to accept it than to notice a wrong row, group or analysis, or a result that was never offered. The review will
say so in its methods and limitations, and will not claim independent duplicate extraction.

## Unchanged
Full-text selection, RoB 2, INSPECT-SR, ROB-ME and the analysis plan.
