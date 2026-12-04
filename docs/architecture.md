# Architecture

## One idea

**The AI proposes, deterministic code decides.** Models read text and propose facts, claims and quoted evidence. Only pure code validates the evidence, applies the decision table, applies the safety rules and talks to GitHub. A model can lower certainty; it can never raise it past what the code can verify.

## Components

```
              Streamlit UI (public, plain text only)           GitHub (PR webhook, COMMENT reviews only)
                       │                                                   │  signed webhook
                       ▼                                                   ▼
                  FastAPI service  ──────────────────────────────  allow-listed repos only
   (API key, rate limit, body limit, daily + per-run cost caps, production start checks)
                       │ Celery job (Redis)                                │
                       ▼                                                   │
   ┌──────────────────────────── worker ──────────────────────────────┐   │
   │ 1 DERIVE   description → capability tags → hybrid retrieval over  │   │
   │            345 ASVS requirements (BM25 + dense + RRF + tag filter)│   │
   │            → cross-encoder rerank → applicability judge           │   │
   │            (quoted phrase must really be in the description)      │   │
   │            → Mandatory / Recommended / Not applicable (code)      │   │
   │ 2 REVIEW   developer promotes, demotes, removes, confirms (logged)│   │
   │ 3 CONTEXT  changed files → ast → routes, Depends(), helpers,      │   │
   │            middleware, models, 2 levels deep, 80 KB budget;       │   │
   │            everything unread is recorded as Unresolved/NotAnalysed│   │
   │ 4 STATIC   Semgrep once per run, own venv, 19 original rules      │   │
   │ 5 VERIFY   per requirement: agent (tool loop, ≤ 8 calls)          │   │
   │            → independent verifier prompt                          │   │
   │            → decide(): evidence validator + inert-evidence check  │   │
   │              + Table 8 rules + safety rules S1–S3                 │   │
   │            → job-layer enforce() re-checks every result           │   │
   │ 6 REPORT   safe Markdown / plain text, evidence snippets only     │   │
   └──────────────────────────────────────────────────────────────────┘   │
                       │                                                   │
                       ▼                                                   ▼
              PostgreSQL (runs, run_events, finding_feedback; Alembic)   review comment
```

## Trust boundaries

| Input | Trusted? | Treated as |
|---|---|---|
| Feature description, pasted code, repository files, PR text | **No** (hostile by assumption) | data; wrapped under a per-call nonce; never instructions |
| Model output (claims, evidence, explanations, fixes) | **No** | proposals; every claim re-checked against the real code; explanation text passed through `safe_text` before any report or comment |
| Semgrep output | Partly | a finding needs a validated location; "no finding" is not "clean" unless coverage is proven |
| ASVS data, rules, decision table | Yes | the standard of reference |

## How a verdict is decided (`securespec/verify/decide.py`, detail in `docs/verification.md`)

- **Satisfied** needs all of: valid executable evidence inside the analysed code (exact quoted lines, ≤ 4 spans, ≤ 40 lines each); evidence that is not inert (not dead, unreachable, a no-op guard, or a function nothing calls; decision v2); independent verifier agreement; **no** blocker for the route (unread middleware, unresolved import, unparsed file); Semgrep ran and covered every analysed file.
- **Violated** needs validated evidence and either Semgrep confirmation, or verifier agreement plus a second agreeing agent sample. An *absence* claim (a control is missing) is refused when anything near the route is unread.
- A Semgrep finding and a Satisfied claim together give **Insufficient Evidence** with both views shown; a conflict is never overruled.
- Everything else, and every model error, timeout, cost cap or cancellation, is **Insufficient Evidence**. The safe direction is always down.

## Known structural limits

- Live-but-irrelevant evidence cannot be recognised structurally; only the independent verifier stands in the way (`docs/prompt_injection.md`).
- Calls into third-party packages are noted but are not blockers, so a control hidden behind an external service can still be accepted (`docs/error_analysis_test_s_run1.md`, rows 2-4).
- Python/FastAPI only; the code snapshot is what was supplied (not the running system).

## Deployment shape

One VM, Docker Compose, a TLS reverse proxy as the only public surface; the API is on the private network (UI and webhook go through the proxy). Interactive API docs are disabled when `ENVIRONMENT=production`. Details: `docs/runbook.md`. Status: not deployed.
