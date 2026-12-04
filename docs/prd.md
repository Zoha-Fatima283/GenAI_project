# Product requirements: Ship It?

Status column = what is actually measured or verified today (see `docs/results_index.md`).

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
| F3 | Requirement derivation with developer review | built; **evaluation not run** |
| F4 | Verification: Semgrep, agent, independent verifier, decision table | built; measured on the test split (S run 1) |
| F5 | Report (safe Markdown, suggested fixes) | built, tested |
| F6 | GitHub: read PR, COMMENT review, signed webhook | built, tested against a fake GitHub; **no real PR yet** |
| F7 | Streamlit UI, run list, feedback, dashboard | built, tested with `AppTest` |

## Success metrics and where we stand
| Metric (proposal target) | Measured | Met? |
|---|---|---|
| Macro-F1 on the 60-item test set ≥ 0.80 | S run 1: 0.624 (B1: 0.354) | **No** |
| False-assurance rate ≤ 5 % | S run 1: 0.038 (1 of 26); B1: 0.077 | Yes (one run; 2 rows were API errors) |
| S beats B1 and B2 | beats B1 on macro-F1 and accuracy; B2 not measured | Partly |
| Derivation Recall@10 ≥ 0.90, Mandatory F1 ≥ 0.80 | not run (dev set earlier: Recall@10 0.902 on 17 items) | Unknown |
| Cost per PR (proposal ~USD 0.10 median) | not measured on a full PR; S run 1 total understated (`docs/pricing_check.md`) | Unknown |
| Latency p95 ≤ 180 s | S run 1 mean 16.3 s per requirement row; no PR-level measurement | Unknown |
| Usability: checklist vs tool, 3 classmates | protocol ready, no sessions | Not done |

## Constraints
Free-tier API limits (429s; progress is checkpointed); free-tier data may be used by Google to improve products, so a deployment for other people's code needs a paid, billing-enabled key; benchmark labels are AI-drafted with no human labellers.
