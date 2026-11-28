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
| Derivation evaluation: metrics, gold-set runner, labeller agreement | 🚧 | `securespec/metrics.py`, `scripts/eval_derivation.py`, `scripts/label_agreement.py` |
| Derivation alternatives comparison (Table 10) | 🚧 | `securespec/baseline.py`, `scripts/eval_ablation.py` |
| Repository context retriever (F2) | ✅ | `securespec/context/` (offline-tested; real GitHub PR not yet run) |
| Semgrep runner + 19 original ASVS-mapped rules with fixtures (F4) | ✅ | `securespec/verify/semgrep_runner.py`, `verify/rules/` |
| Evidence validator, Table 8 verdict rules, job-layer invariants (F4) | ✅ | `securespec/verify/evidence.py`, `decide.py`, `invariants.py` |
| Verification agent, independent verifier, run budget (F4) | 🚧 | `securespec/verify/agent.py`, `engine.py`, `budget.py`: offline-tested with a scripted model; **never run against live Gemini yet** |
| Report with suggested fixes (F5) | ✅ | `securespec/report.py`, `GET /runs/{id}/report` |
| FastAPI service, Celery worker, PostgreSQL, Alembic (F1) | 🚧 | `securespec/service/`, `migrations/`: tested on SQLite; PostgreSQL and Docker build not yet run |
| GitHub: PR reading, comment-only review, webhook (F6) | 🚧 | `securespec/github_client/`, `service/`: tested against a fake GitHub; no real PR yet |
| Streamlit interface, dashboard, feedback buttons (F7) | ✅ | `securespec/ui/` (Streamlit `AppTest` tests) |
| Hardening: size/rate limits, redaction, JSON logs, cost caps, production checks | ✅ | `securespec/service/hardening.py` |
| CI, CD, production compose + TLS proxy | 🚧 | `.github/workflows/`, `compose.prod.yml`, `deploy/`: written, never executed |
| Verification benchmark: 20 dev items, B1, B2, metrics, eval script | 🚧 | `benchmark/verification/dev/`, `securespec/verify/bench.py`, `scripts/eval_verification.py`; **test split (60 items) and live results still missing** |

## Repository layout

```
securespec/                Python package
  config.py                Settings loaded from .env (model name is configuration)
  schemas.py               Verdict and requirement schemas (change only by team agreement)
  taxonomy.py              Fixed capability taxonomy and tag validation
  limits.py                PR size limits and file prioritisation
  llm.py                   Structured LLM calls: JSON schema, validation, retry, safe errors
  capabilities.py          Feature description -> capability tags
  asvs_index.py            Load and filter the ASVS knowledge base
  retrieval.py             Hybrid retrieval (BM25 + dense embeddings + reciprocal rank fusion)
  derive.py                derive_candidates(): description -> candidate ASVS requirements
  rerank.py                Cross-encoder reranker over hybrid retrieval hits
  judge.py                 Applicability judge (LLM proposes, code validates quoted phrase)
  classify.py              Deterministic Mandatory/Recommended/Not applicable classifier
  pipeline.py              derive_requirements(): description -> classified requirements
  review.py                Developer promote/demote/remove/confirm with an edit log
  metrics.py               Recall@k, precision/recall/F1, Cohen's kappa, citation correctness
  baseline.py              LLM-only baseline (no retrieval) for the comparison

scripts/
  import_asvs.py           Convert the official ASVS CSV/JSON to data/asvs_v5.jsonl
  tag_asvs.py              LLM-proposed capability tags for ASVS requirements
  search_asvs.py           Keyword search over ASVS (helps when writing gold sets)
  show_asvs.py             Display ASVS requirement details by ID
  eval_retrieval.py        Recall@k for the retrieval variants
  check_gemini.py          Preflight check for the API key and model
  smoke_llm.py             One live structured call
  smoke_judge.py           Live check of the applicability judge
  run_derivation.py        Live end-to-end derivation from a description
  eval_derivation.py       Evaluate derivation on the gold set (Table 13)
  eval_ablation.py         Compare derivation approaches (Table 10)
  label_agreement.py       Cohen's kappa between two labellers, list of disagreements

tests/                     pytest suite, one module per component (offline, no API key)
  test_classify.py
  test_judge.py
data/                      Generated ASVS files and the embedding cache (see .gitignore)

benchmark/
  dev/
    descriptions.json      Development queries and gold ASVS labels (17 items)
    capability_cache.json  Cached capability extraction results
  test/                    Frozen test set (60 items, do not touch before evaluation)
  derivation/
    README.md              Gold set format and labelling procedure
    descriptions.json      50-description gold set (to be added)
docs/
  results_retrieval.md     Recall@10 and Recall@20 results on the dev set

docker-compose.yml         PostgreSQL + pgvector and Redis for later components
```

## Setup

Requirements: Python 3.14 (the Docker images and CI use 3.14), Git, a Gemini API key from [Google AI Studio](https://aistudio.google.com/). Docker is only needed for the database and Redis, which later components use.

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
```

**Never commit `.env` or put a key in source code.** It is listed in `.gitignore`. If a key is ever exposed, revoke it in AI Studio and create a new one; removing it from the latest commit is not enough because git history keeps it.

Model names change over time. Run `python -m scripts.check_gemini` to list the models your key can use, then set `LLM_MODEL` accordingly.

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
- The cross-encoder reranker from the proposal (Figure 3) is not implemented yet.
- **Interface for the next component:** `derive_candidates(description)` returns a `CandidateSet` (capabilities, rejected tags, filter flags and the ranked candidates with scores). The applicability judge and the Mandatory/Recommended classifier take that as input.
- **Interface for the next component:** `derive_requirements(description, target_level)` returns a
  `DerivationRun` (classified requirements, capabilities, warnings, edit log). After developer review,
  `review.confirmed_requirements(run)` gives the list the verification step should check.
- The derivation gold set (50 descriptions) is not labelled yet, so derivation results are pending.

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

## What is NOT done (honest list)

- No live Gemini run exists: the agent prompts, thought-signature replay and cost estimates are unverified. First step: `python -m scripts.eval_verification --split dev --system S --limit 4`.
- The 60-item frozen test split, exploit tests and two-labeller agreement (kappa) are not created; the 20 dev items were written and labelled by one person.
- Docker build, `docker compose up`, PostgreSQL and a real GitHub pull request have not been exercised. See `docs/runbook.md` for the exact commands.
- Out of scope so far: X1-X3, local-model comparison, peer usability test, demo paper, pitch.

## Running and operating

See `docs/runbook.md` (start, deploy, secrets, incidents), `docs/verification.md` (how a verdict is decided) and `docs/ai_card.md` (model card and limits).

## Licence and attribution

The ASVS requirement text comes from the [OWASP Application Security Verification Standard](https://github.com/OWASP/ASVS) 5.0.0, licensed CC BY-SA 4.0. Semgrep rules, if redistributed, keep their own licences. Add the project's own licence here once the team decides.
