---
title: Ship It? ASVS requirement checker
emoji: 🛡️
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
short_description: Derive OWASP ASVS requirements and check FastAPI code against them
---

# Ship It? — Intent-Aware Security Requirement Derivation for Python/FastAPI

**AI-4009 Generative AI · FAST-NUCES · Department of Computer Science · Section CS-B**
Track: Pure Product

Ship It? reads a feature description and the code (or GitHub pull request) that implements it, derives the **OWASP ASVS 5.0.0** security requirements that apply to that feature, and checks each one against the code and its repository context. Every requirement gets one of three verdicts, with evidence and without changing the code:

| Verdict | Meaning |
|---|---|
| **Satisfied** | Positive evidence of a correct control was found and nothing contradicts it |
| **Violated** | Validated evidence shows the required control is missing or wrong |
| **Insufficient Evidence** | The decisive logic could not be located, validated, or the sources conflict |

> Design rule: the AI may propose facts and judgements, but only deterministic code validates evidence, assigns the final verdict, or talks to GitHub. Ship It? must never silently invent certainty.

## Team

| Member | Roll no. | Primary area (update if the split changes) |
|---|---|---|
| Zibyah Ahmad | 23I-0734 | Requirement derivation |
| Zoha Fatima | 23I-0823 | Verification (Semgrep, agent, evidence, verdicts) |
| Fatima Tuz Zahra | 23I-3084 | Back end, GitHub App, context retrieval, deployment |

## Current status

Legend: ✅ done · 🚧 in progress · ⬜ not started. Update this table in every pull request that changes a status.

| Feature / component | Status | Where |
|---|---|---|
| Schemas, capability taxonomy, size limits (Table 14) | ✅ | `securespec/schemas.py`, `taxonomy.py`, `limits.py` |
| ASVS 5.0.0 importer | ✅ | `scripts/import_asvs.py` |
| ASVS loader and filters | ✅ | `securespec/asvs_index.py` |
| Structured LLM wrapper (Gemini, retry, safe errors) | ✅ | `securespec/llm.py` |
| Capability extraction (F3, step 1) | ✅ | `securespec/capabilities.py` |
| ASVS capability tagging script | ✅ | `scripts/tag_asvs.py` |
| Hybrid retrieval: BM25 + dense + RRF + tag filter (F3, step 2) | ✅ | `securespec/retrieval.py`, `derive.py` |
| Retrieval evaluation on the dev set (Recall@k) | ✅ | `scripts/eval_retrieval.py`, `docs/results_retrieval.md` |
| Cross-encoder reranker (F3, step 2b) | ✅ | `securespec/rerank.py` |
| Applicability judge with quoted-phrase validation (F3) | ✅ | `securespec/judge.py` |
| Mandatory/Recommended/Not applicable classifier (F3) | ✅ | `securespec/classify.py` |
| End-to-end derivation pipeline and developer review (F3) | ✅ | `securespec/pipeline.py`, `review.py` |
| Derivation evaluation: metrics, gold-set runner, labeller agreement | 🚧 | `securespec/metrics.py`, `scripts/eval_derivation.py`. 50 gold lists written by an AI assistant (marked `labelled_by`, no kappa); **evaluation not run yet** (`docs/results_derivation.md`) |
| Derivation alternatives comparison (Table 10) | 🚧 | `securespec/baseline.py`, `scripts/eval_ablation.py` |
| Repository context retriever (F2) | ✅ | `securespec/context/` (offline-tested; real GitHub PR not yet run) |
| Semgrep runner + 19 original ASVS-mapped rules with fixtures (F4) | ✅ | `securespec/verify/semgrep_runner.py`, `verify/rules/` |
| Evidence validator, Table 8 verdict rules, job-layer invariants (F4) | ✅ | `securespec/verify/evidence.py`, `decide.py`, `invariants.py` |
| Verification agent, independent verifier, run budget (F4) | ✅ | `securespec/verify/agent.py`, `engine.py`, `budget.py`. Decision version v2 adds an inert-evidence check (`docs/prompt_injection.md`); the measured S run 1 used v1. |
| Report with suggested fixes (F5) | ✅ | `securespec/report.py`, `GET /runs/{id}/report` |
| FastAPI service, Celery worker, PostgreSQL (F1) | ✅ | `securespec/service/`: runs under `docker compose` with PostgreSQL; derive, confirm, verify and report work end to end. Offline tests use SQLite. |
| Alembic migrations | ✅ | `migrations/`: `upgrade head`, `downgrade base`, `upgrade head` and `alembic check` verified on PostgreSQL 16.15 (not via compose; see `docs/database_verification.md`) |
| GitHub: PR reading, comment-only review, webhook (F6) | 🚧 | `securespec/github_client/`, `service/`: tested against a fake GitHub; no real PR yet |
| Streamlit interface, dashboard, feedback buttons (F7) | ✅ | `securespec/ui/`: `AppTest` tests, and the analyse, confirm and report pages used in Docker. Dashboard and feedback buttons not yet checked by hand in Docker. |
| Hardening: size/rate limits, redaction, JSON logs, cost caps, production checks | ✅ | `securespec/service/hardening.py` |
| CI, CD, production compose + TLS proxy | 🚧 | CI ✅ passing on GitHub (lint, Semgrep rule tests, 541 tests, migrations check, Docker image builds, dependency audit). CD, `compose.prod.yml` and the TLS proxy: written, never executed |
| Windows support: environment check, Semgrep on native Windows | ✅ | `scripts/check_env.py`, `scripts/dev.ps1`; the full test suite passes on Windows with a real Semgrep |
| Verification benchmark: 20 dev items, 60 frozen test items, B1, B2, B3, ablations A1-A3, metrics, eval script | 🚧 | `benchmark/verification/`, `securespec/verify/bench.py`, `scripts/eval_verification.py`. Measured on the test split so far: **B1 and S run 1 only** (`docs/results_index.md`). Test labels are AI-drafted and confirmed by exploit tests; no human labeller. |

## Repository layout

```
securespec/                Python package
  config.py                Settings loaded from .env (model names are configuration)
  schemas.py               Verdict and requirement schemas (change only by team agreement)
  taxonomy.py, limits.py   Capability taxonomy; PR size limits and file prioritisation
  llm.py                   Structured LLM calls: JSON schema, validation, retry, safe errors
  capabilities.py          Feature description -> capability tags
  asvs_index.py            Load and filter the ASVS knowledge base
  retrieval.py, rerank.py  Hybrid retrieval (BM25 + dense + RRF) and the cross-encoder reranker
  derive.py, judge.py      Candidate retrieval; applicability judge (LLM proposes, code validates)
  classify.py, pipeline.py Mandatory/Recommended/Not applicable; derive_requirements()
  review.py                Developer promote/demote/remove/confirm with an edit log
  metrics.py, baseline.py  Metrics (Recall@k, F1, kappa); LLM-only baseline
  textlines.py             Line counting that matches Python and GitHub
  report.py                Report model, suggested fixes, safe Markdown
  context/                 Repository context retriever (F2): files, routes, blockers for unread code
  github_client/           GitHub App: PR reading, comment-only review, webhook signature check
  verify/                  Verification (F4): Semgrep runner + 19 rules, evidence validator,
                           Table 8 decision rules, agent, verifier, run budget, benchmark code
  service/                 FastAPI app, Celery worker, jobs, database, hardening, environment check
  ui/                      Streamlit interface, dashboard theme, API client

scripts/
  import_asvs.py, tag_asvs.py, validate_tagged_asvs.py   Build and tag the ASVS data
  search_asvs.py, show_asvs.py                          Look up ASVS requirements
  eval_retrieval.py, eval_derivation.py, eval_ablation.py, label_agreement.py   Derivation evaluation
  eval_verification.py     Verification evaluation (systems S, B1, B2; --pause, --full-flags)
  freeze_benchmark.py      Freeze the verification test split (once, after labels are final)
  check_gemini.py          Which models can this key really use? (one tiny request each)
  check_env.py             Check the configuration without printing any secret
  smoke_*.py, run_derivation.py   Small live checks
  dev.ps1                  Windows helper for setup and tests

tests/                     pytest suite, offline, no API key needed
benchmark/                 Derivation dev set; verification dev items (20) and the frozen test split
docs/                      Results, runbook, verification doc, AI card, component notes
migrations/, alembic.ini   Alembic database migrations
Dockerfile (single-container Hugging Face Space, see docs/deployment.md), Dockerfile.api, Dockerfile.ui, docker-compose.yml, compose.prod.yml, deploy/   Containers and production proxy
.github/                   CI, CD, Dependabot, templates
```

## Setup

Requirements: Python 3.14 (the Docker images and CI use 3.14), Git, Docker Desktop (for the full app), and a Gemini API key from [Google AI Studio](https://aistudio.google.com/). Use a personal Google account: university or organisation accounts often have the Gemini API disabled (403 PERMISSION_DENIED).

```bash
git clone <repo-url>
cd <repo-folder>

python -m venv .venv
# Windows PowerShell:  .venv\Scripts\Activate.ps1
# macOS / Linux:       source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env        # Windows: copy .env.example .env
```

Edit `.env` and set your own key:

```
GEMINI_API_KEY=<your key>
LLM_MODEL=gemini-3.5-flash-lite
VERIFY_MODEL=gemini-3.8-flash          # the investigating agent
VERIFIER_MODEL=gemini-3.1-flash-lite   # the independent second pass
LLM_TIMEOUT_S=45
```

**Never commit `.env` or put a key in source code.** It is listed in `.gitignore`. If a key is ever exposed, revoke it in AI Studio and create a new one; removing it from the latest commit is not enough because git history keeps it.

Model names, speed and access change over time. Run `python -m scripts.check_gemini`: it lists the models and sends one tiny request to each configured model, printing `ok` or the HTTP code and how long it took. Pick fast models that say `ok`. A 429 means the rate limit, a 503 or 504 means Google is busy.

### Prepare the ASVS data

```bash
git clone --depth 1 https://github.com/OWASP/ASVS.git ../ASVS
python scripts/import_asvs.py <path-to-ASVS-5.0-CSV> --show-columns   # check column names
python scripts/import_asvs.py <path-to-ASVS-5.0-CSV>                  # writes data/asvs_v5.jsonl
python scripts/tag_asvs.py                                            # writes data/asvs_tagged.jsonl (uses the API)
```

The generated JSONL files are not committed, except `data/asvs_tagged.jsonl`, which holds the capability tags the team reviews and corrects by hand. The first retrieval run downloads the embedding model `BAAI/bge-small-en-v1.5` (about 130 MB) and caches the embeddings in `data/asvs_embeddings.npz`.

## Usage

```bash
pytest                                       # unit tests, fully offline
python -m scripts.check_gemini               # verify key and model
python -m scripts.smoke_llm                  # one live structured call
python -m scripts.search_asvs upload         # find ASVS requirements by keyword
python -m scripts.show_asvs <asvs-id>        # show one requirement in full
python -m scripts.smoke_judge                                  # live: judge one description
python -m scripts.run_derivation "<description>" --level 1     # live: full derivation
python -m scripts.eval_derivation --errors --write docs/results_derivation.md
python -m scripts.eval_ablation --write docs/results_ablation.md
python -m scripts.label_agreement benchmark/derivation/labels_a.json benchmark/derivation/labels_b.json
python -m scripts.check_env                                    # configuration check, never prints values
python -m scripts.eval_verification --split dev --system B1    # free baseline, Semgrep only
python -m scripts.eval_verification --split dev --system S --limit 4 --pause 10   # live, costs money
```

Run the whole application (PostgreSQL, Redis, API, worker, UI):

```bash
copy .env.example .env     # then set GEMINI_API_KEY in .env
docker compose up --build  # UI at http://127.0.0.1:8501, API at http://127.0.0.1:8000/ready
```

From Python:

```python
from securespec.derive import derive_candidates

result = derive_candidates("An endpoint that returns an invoice by its ID to the logged-in user")
print(result.capabilities)
for c in result.candidates[:5]:
    print(c.requirement.asvs_id, round(c.score, 4), c.requirement.text[:80])
```

## How requirement derivation works (implemented part)

1. **Capability extraction.** An LLM maps the feature description to tags from a fixed taxonomy using a JSON schema. Deterministic code rejects any tag outside the taxonomy. The description is passed as delimited data, and the prompt says to ignore instructions inside it.
2. **Metadata filter.** The ASVS index is narrowed to requirements whose capability tags overlap the extracted tags. If too few remain, the filter is skipped and the result says so.
3. **Hybrid retrieval.** BM25 and dense embeddings each rank the candidates. Reciprocal rank fusion (k = 60) merges the two rankings.
4. **Output.** The top-K candidates with scores and per-signal ranks, ready for the applicability judge and classifier.

Candidates include requirements of all ASVS levels. The classifier decides later which are Mandatory (target level, code-verifiable, strong match) and which are Recommended.

## Retrieval evaluation (Step 6)

The retrieval pipeline is evaluated on a development benchmark of 17 feature descriptions with 32 gold ASVS requirement labels in total. Four variants are compared:

1. BM25 keyword retrieval
2. Dense semantic retrieval
3. Hybrid retrieval using reciprocal rank fusion (RRF)
4. Hybrid retrieval with capability-based tag filtering

Metrics: Recall@10 and Recall@20, averaged over the descriptions. Capability extraction results are cached in `benchmark/dev/capability_cache.json` so that repeated evaluation runs make no API calls.

```bash
python -m scripts.eval_retrieval --write docs/results_retrieval.md
```

### Development results

| Retrieval variant | Recall@10 | Recall@20 |
|---|---|---|
| BM25 only | 0.775 | 0.794 |
| Dense only | 0.853 | 0.882 |
| Hybrid (RRF) | 0.824 | 0.922 |
| Hybrid + tag filter | 0.902 | 0.971 |

Reading the table:

- The tag filter gives the largest gain: +0.078 Recall@10 and +0.049 Recall@20 over plain hybrid retrieval.
- Plain hybrid retrieval is better than dense-only at Recall@20 but slightly lower at Recall@10, so fusion by itself did not help the top ranks on this set.
- The proposal's initial target (Recall@10 ≥ 0.90) is met numerically by the best variant, but the margin is very small.

Limitations of these numbers: the set has only 17 items and 32 gold labels, so one extra hit or miss changes a score noticeably, and the descriptions were also used to develop the pipeline. The results are preliminary. They must be re-measured on the 50-description requirement identification set from the proposal and the frozen benchmark before any general performance claim is made.

## Known gaps and handoff notes

- The derivation dev set has 17 items; the proposal plans 20.
- Gold sets so far were labelled by one person. The proposal's procedure (two independent labellers, a third to resolve, Cohen's kappa reported) still has to be applied to the 50-description set.
- **Interface for the next component:** `derive_candidates(description)` returns a `CandidateSet` (capabilities, rejected tags, filter flags and the ranked candidates with scores). The applicability judge and the Mandatory/Recommended classifier take that as input.
- **Interface for the next component:** `derive_requirements(description, target_level)` returns a
  `DerivationRun` (classified requirements, capabilities, warnings, edit log). After developer review,
  `review.confirmed_requirements(run)` gives the list the verification step should check.
- The derivation gold set (50 descriptions) is labelled by an AI assistant only (no human labeller). The derivation evaluation has been run once (Recall@10 0.330, Mandatory F1 0.576; targets not met; `docs/results_derivation.md`). 30 judge decisions were rated by two AI raters (Claude and Gemini) used instead of human raters with the teacher's approval; agreement between AIs only, not human or inter-annotator agreement (`docs/human_rating/results_rating.md`).
- The model sometimes attributes one flaw to a neighbouring requirement. Example from a live run: `os.system` with user input was also reported under ASVS 1.3.2 (`eval`/dynamic code), on the model's judgement alone, in addition to the correct command-injection finding. Use the feedback buttons and count such cases in the error analysis.
- Google API limits: a free or low-tier key hits 429 quickly. A rate-limited evaluation run is marked with a warning in its report and must not be used for numbers.

## Team workflow

- Work on a feature branch (`feature/<area>`), never directly on `main`.
- One logical change per commit, using prefixes: `feat:`, `fix:`, `test:`, `docs:`, `refactor:`, `chore:`, `data:`.
- Run `pytest` before every commit.
- Open a pull request for every merge and have a teammate review it.
- `schemas.py` is a shared interface. Change it only after agreement in the team chat, and mention the change in the pull request.
- The 60-item test set in `benchmark/test/` is frozen before evaluation. Tune prompts only on `benchmark/dev/`.

## Responsible AI and privacy

- Unsupported claims are downgraded to Insufficient Evidence, never shown as Violated.
- Developers confirm the derived requirements before verification; the tool never changes code and, as a GitHub App, posts comments only.
- Code sent to a hosted model leaves the user's machine. The product shows a notice, sends only the files it needs, and keeps findings and short evidence snippets, not full source code.
- API errors are reported with status codes only; keys are never written to logs.

## What is done and what is not (honest list)

Every number below is in a file listed in `docs/results_index.md`. Nothing here is estimated.

**Done and checked**
- All planned components (S0 to S7) exist in code. 632 offline tests pass (`python -m pytest -q`); lint is clean for `securespec`, `tests`, `scripts`, `migrations`, `benchmark`.
- A frozen 60-item verification test set (26 vulnerable/secure pairs + 8 incomplete items, hash-manifested) with exploit tests for the complete pairs.
- Measured on that set (one run each, free-tier models `gemini-3.5-flash-lite` / `gemini-3.1-flash-lite`): **B1** (Semgrep only) accuracy 0.350, macro-F1 0.354, false assurance 0.077; **S run 1** accuracy 0.683, macro-F1 0.624, violation precision 0.833, recall 0.769, false assurance 0.038 (1 of 26). 2 of the 60 S rows were API errors; 49 of 60 were recovered from a console log after a checkpoint was deleted by mistake (as recorded by the team; those rows have no cost and no flags). Error analysis: `docs/error_analysis_test_s_run1.md`.
- `alembic upgrade head` on a real PostgreSQL 16.15 (`docs/database_verification.md`). OpenAPI schema validates (`tests/test_openapi.py`).
- 42 prompt-injection attack cases offline (`docs/prompt_injection.md`); two real weaknesses found and fixed (inert evidence accepted; reference-style images not stripped).

**Not done, or not verified**
- **Macro-F1 target (>= 0.80) is not met** by S run 1 (0.624). B2, B3 and ablations A1-A3 are not measured yet, so "S beats B1 and B2" is shown against B1 only. Run-to-run variance is not measured (one run per configuration).
- Decision v2 (inert-evidence check) has **not been run live**; the S numbers are for v1.
- The test labels were drafted and labelled by an AI assistant and confirmed by exploit tests, **not** by independent human labellers: there is no inter-annotator agreement. The derivation gold lists are AI-labelled too. Which AI tools were used for the code, tests, labels and documentation, and how that shows in the commit history (12 commits authored "Claude", one `Co-Authored-By` line), is declared in `docs/ai_tool_declaration.md`; the secret scan of the history is in `docs/security_scan.md`.
- Derivation evaluation (Recall@10, F1): not run. Prompt injection against the real models: script written, not run. Usability test: protocol and materials only, no sessions. Real GitHub App and a real PR comment: not exercised. Production deployment and public URL: not done. Dependabot PR #16 (sentence-transformers 6): not merged.
- The free tier was used for the measured runs; Google states that free-tier prompts may be used to improve its products (`docs/pricing_check.md`).

## Running and operating

See `docs/runbook.md` (start, deploy, secrets, incidents), `docs/verification.md` (how a verdict is decided) and `docs/ai_card.md` (model card and limits).

## Licence and attribution

The ASVS requirement text comes from the [OWASP Application Security Verification Standard](https://github.com/OWASP/ASVS) 5.0.0, licensed CC BY-SA 4.0. Semgrep rules, if redistributed, keep their own licences. Add the project's own licence here once the team decides.
