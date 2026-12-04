# Usability test protocol: ASVS checklist vs Ship It?

**Status: protocol and materials prepared. NO session has been run. There are no results and none are claimed.** The team runs the sessions; every number below the "Results" heading is a placeholder until real data exists.

## Question

Do three classmates make better security decisions on six small pull requests, and how do they rate the experience, with an ASVS checklist compared with Ship It? Descriptive only: with 3 participants no statistical test is meaningful and none is planned.

## Materials (generated, not hand-made)

```powershell
python -m scripts.make_usability_materials --out usability_build
```

- `usability_build/pr_repo`: a git repository with `main` and six branches `pr-1`..`pr-6`, one small FastAPI pull request each. Push it to a **test** repository on GitHub and open six pull requests `pr-N` → `main` (this also serves task 5, the GitHub App check).
- `usability_build/checklist.md`: all 52 ASVS 5.0.0 Level 1 code-verifiable requirements. **Not tailored to the six PRs** (a tailored list would favour the baseline).
- `usability_build/answer_key.md`: **organiser only**; git-ignored. It holds the benchmark truth for each PR.
- `usability/recording_sheet.csv`, `usability/sus_sheet.csv`: blank templates. Copy to `usability/data_*.csv` (git-ignored) when filling in.

### How the six PRs were chosen

A rule fixed before looking at any system result: the first item alphabetically in each of six categories (authn, fla, idor, inj, ssrf, file), alternating vulnerable / secure in that order: PR 1 vulnerable, PR 2 secure, PR 3 vulnerable, PR 4 secure, PR 5 vulnerable, PR 6 secure. So three PRs contain a real flaw and three are correct, and reviewers can be wrong in both directions.

Disclosure: the test items come from the frozen verification benchmark, so Ship It? has been run on these items. On S run 1 (one requirement per item, `docs/results_verification_test_s_run1.md`) the system was right on the items behind PR 1, 2, 3 and 5 and wrong on PR 4 (Insufficient instead of Satisfied) and PR 6 (Violated instead of Satisfied). In the study the tool derives its own requirements per PR, so this is context, not a prediction. The truth labels were drafted by an AI assistant and confirmed by exploit tests, not by independent human labellers.

## Participants and ethics

Three classmates, volunteering, no grade consequence, identified only as P1-P3 (no names in any file). Code is synthetic. Tell them: they may stop at any time; the tool is being evaluated, not them; screen recordings only with written agreement. Data kept: the two sheets above and their short free-text answers.

## Design

Each participant reviews the **same six PRs twice**: once with the checklist (condition **C**), once with Ship It? (condition **T**), in two sessions at least 24 hours apart.

| Participant | Session 1 | Session 2 |
|---|---|---|
| P1 | C | T |
| P2 | T | C |
| P3 | C | T |

With three people the order cannot be balanced (two did C first, one did T first). This is a known weakness: **the second session sees the same code**, so memory of session 1 can inflate session 2 whichever condition it is. Report order next to every number. A stronger alternative, if you decide to deviate from "same six PRs": use the other variant of each pair in session 2 (the vulnerable one becomes secure and vice versa); that removes memory but the PRs are then no longer identical.

## Session procedure (about 60 minutes)

1. 5 min: consent, explain the task. Say nothing about which PRs are vulnerable or how many.
2. Condition C: the participant gets the checklist and the PR diff. Condition T: the participant opens the Ship It? report for that PR (describe the feature, confirm requirements, read verdicts and evidence). They may follow evidence links into the code.
3. For each PR, at most **8 minutes** (a proposal; change it before the first session, then keep it for all). Start a stopwatch when they open the PR.
4. They give a decision: **Problem found / Looks fine / Cannot tell**, and confidence 1-5. Condition T: also note whether they opened the evidence and whether they accepted the tool's verdict (record verbatim what the tool said).
5. After the six PRs: the 10-item SUS (below), then three questions: what helped most, what was confusing, what would you not trust.
6. For T sessions, run Ship It? **before** the session, once per PR, record the run id and any API error, and give every participant the same report. Do not re-run to get a nicer result.

## What is recorded (`recording_sheet.csv`)

`participant, condition (C/T), session_date, session_order (1/2), pr (1-6), decision, confidence_1to5, seconds, opened_evidence (T only), notes`.

## Measures

- **Correct decisions** out of 6 per participant per condition: "Problem found" on PR 1, 3, 5 and "Looks fine" on PR 2, 4, 6. "Cannot tell" is neither right nor wrong; count it separately.
- **False assurance:** "Looks fine" on PR 1, 3 or 5 (counted separately, it is the costly error).
- **Time per PR** (seconds); report median and range, never a mean of three.
- **SUS** (System Usability Scale, Brooke 1996), 1 = strongly disagree … 5 = strongly agree: (1) I think that I would like to use this system frequently. (2) I found the system unnecessarily complex. (3) I thought the system was easy to use. (4) I think that I would need the support of a technical person to be able to use this system. (5) I found the various functions in this system were well integrated. (6) I thought there was too much inconsistency in this system. (7) I would imagine that most people would learn to use this system very quickly. (8) I found the system very cumbersome to use. (9) I felt very confident using the system. (10) I needed to learn a lot of things before I could get going with this system. Score: odd items (answer − 1), even items (5 − answer), sum × 2.5, range 0-100. Fill it for **both** conditions (the checklist counts as "the system" in C).

## Analysis plan (fixed now)

Per participant and condition: correct decisions, "cannot tell" count, false assurance count, median seconds, SUS. Show every participant's numbers in one table, with session order. Write one cautious sentence per measure. No averages across three people presented as a result, no p-values, no claim that the difference generalises.

## Results

**NOT DONE.** No sessions have been run. Table to fill after the sessions:

| Participant | Order | Cond. | Correct /6 | Cannot tell | False assurance | Median s | SUS |
|---|---|---|---|---|---|---|---|
| P1 | 1 | C | TBD | TBD | TBD | TBD | TBD |
| P1 | 2 | T | TBD | TBD | TBD | TBD | TBD |
| P2 | 1 | T | TBD | TBD | TBD | TBD | TBD |
| P2 | 2 | C | TBD | TBD | TBD | TBD | TBD |
| P3 | 1 | C | TBD | TBD | TBD | TBD | TBD |
| P3 | 2 | T | TBD | TBD | TBD | TBD | TBD |
