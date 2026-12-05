# Product requirements: Ship It?

Status column = what is actually measured or verified today (2026-12-05). Every number comes from a file listed in `docs/results_index.md`. All verification numbers are from single runs on the frozen 60-item test split, whose labels were drafted by an AI assistant and confirmed by exploit tests (no independent human labellers).

## Problem
Developers shipping a FastAPI feature rarely know which security requirements apply to it, and when they check, reviewers over-trust tools that say "no findings". Missing evidence is read as safety.

## Users
Student and small-team developers who open pull requests; a reviewer who reads the report. Not security specialists.

## Goals
1. From a feature description, derive the OWASP ASVS 5.0.0 requirements that apply (Mandatory / Recommended) with a quoted reason.
2. Check the code against each confirmed requirement and report **Satisfied / Violated / Insufficient Evidence** with the supporting lines.
3. Never present a missing proof as a pass: false assurance is the worst error.
4. Run on a pasted snippet or a GitHub pull request; post a COMMENT review only.

## Non-goals
Fixing code (suggestions are unverified text), languages other than Python, penetration testing, runtime analysis, ASVS levels above what the data marks code-verifiable.

## Features
| ID | Feature | Status |
|---|---|---|
| F1 | Service: runs, jobs, audit events, privacy rule (pasted code deleted at run end) | built, tested offline and on PostgreSQL 16 |
| F2 | Repository context with explicit "unread" records | built, tested offline |
| F3 | Requirement derivation with developer review | built; evaluated on 50 AI-written descriptions (`docs/results_derivation.md`): Recall@10 0.330, Mandatory F1 0.576; the targets below are not met |
| F4 | Verification: Semgrep, agent, independent verifier, decision table | built; measured on the test split in eight configurations (`docs/results_comparison_test.md`) |
| F5 | Report (safe Markdown, suggested fixes) | built, tested |
| F6 | GitHub: read PR, COMMENT review, signed webhook | built and tested against a fake GitHub; one integration test on a real synthetic pull request posted one COMMENT review with the override model `gemini-3.1-flash-lite` (`docs/github_app_review.md`); not an accuracy result; the webhook-to-review path was not completed in a single run |
| F7 | Streamlit UI, run list, feedback, dashboard | built, tested with `AppTest` |

## Success metrics and where we stand
| Metric (proposal target) | Measured | Met? |
|---|---|---|
| Macro-F1 on the 60-item test set ≥ 0.80 | S run 2 (real requirement wording): 0.692; S run 1: 0.637; B2: 0.793; B3: 0.752; B1: 0.354 | **No** (neither S nor any baseline reaches 0.80) |
| False-assurance rate ≤ 5 % | S run 2: 0.000 (0 of 26); S run 1: 0.038 (1 of 26); B2: 0.038 (1 of 26); B1: 0.077 (2 of 26) | Yes for S run 2 and S run 1 (single runs; a one-item difference) |
| S beats B1 and B2 | S beats B1 on accuracy (0.767 vs 0.350) and macro-F1 (0.692 vs 0.354). S does **not** beat B2 on accuracy (0.767 vs 0.883) or macro-F1 (0.692 vs 0.793). S has fewer false assurances (0 vs 1 of 26) and more abstention (0.217 vs 0.050) | Beats B1; **does not beat B2** |
| Derivation Recall@10 ≥ 0.90, Mandatory F1 ≥ 0.80 | 50-description set, AI-written gold: Recall@10 0.330, Mandatory F1 0.576. Retrieval alone on the 17 dev descriptions: Recall@10 0.902 with the tag filter | **No** on the derivation set |
| Cost per PR (proposal ~USD 0.10 median) | not measured on a set of pull requests. Estimated at list prices (nothing billed, free tier): USD 0.0049 per verified requirement (S run 2). One integration run recorded USD 0.007766 for the verification of 2 requirements (derivation cost not recorded) | Unknown; the one recorded run is well below the target |
| Latency p95 ≤ 180 s | per verified requirement: median 15.3 s, p95 42.3 s (S run 2). One integration run took 34 s from creation to the posted review (2 requirements). No measurement over a set of pull requests | Indicative only |
| Usability: checklist vs tool, 3 classmates | protocol and materials ready; **no session was run** | Not done |

## Constraints
Free-tier API limits (429s and 503s; progress is checkpointed and failed calls are counted); free-tier data may be used by Google to improve products, so a deployment for other people's code needs a paid, billing-enabled key; benchmark labels are AI-drafted with no human labellers; one run per configuration.
