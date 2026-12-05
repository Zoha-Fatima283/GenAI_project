# Reproducibility package

This document tells you how to rebuild the environment, what to run to regenerate each result, and what you will **not** get back exactly. It lists only commands that exist in this repository (`docs/runbook.md`, `README.md`, and the argument parsers of the scripts in `scripts/`). The commands for live runs were not executed again while writing this document, because every live run spends free-tier quota; the offline commands in section 4 need no key.

Read first: **one run per configuration**. Gemini answers are not deterministic, the free-tier quota changes what happens during a run, and run-to-run variance was not measured. A rerun will give numbers close to, not identical to, those in `docs/results_index.md`.

## 1. What you need

| Item | Version used on the development machine | Source |
|---|---|---|
| Python | 3.14 (CI and Dockerfiles use 3.14; `ruff.toml` targets `py314`) | `Dockerfile`, `.github/workflows/ci.yml` |
| Docker Desktop with Compose | 4.100.1 (engine 29.9.3) | README, Prerequisites |
| Git | 2.44.0 | README, Prerequisites |
| Semgrep | 1.187.0 (own virtualenv, `requirements-semgrep.txt`) | `docs/results_verification_dev_B1.md` header |
| Gemini API key | free tier, from Google AI Studio, personal Google account | `docs/results_index.md`, `docs/pricing_check.md` |
| Operating system | Windows with PowerShell | README |

Python dependencies are pinned in `requirements.txt` (service), `requirements-ui.txt` (UI), `requirements-dev.txt` (tests) and `requirements-semgrep.lock` (Semgrep). One pin is there for a reason: `opentelemetry-api<1.46`, because version 1.46.0 broke `fastapi` 0.165 on every request.

## 2. Set up

```powershell
git clone https://github.com/Zoha-Fatima283/GenAI_project.git
cd GenAI_project
git checkout dev
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt -r requirements-ui.txt -r requirements-dev.txt
Copy-Item .env.example .env       # then set GEMINI_API_KEY in .env; never commit .env
python -m scripts.check_env       # lists missing settings, never prints values
python -m scripts.check_gemini    # tests the key and each configured model with one tiny request
```

The ASVS data file `data/asvs_v5.jsonl` is git-ignored and must be built once from the OWASP ASVS repository (steps in `README.md`, section Prerequisites). `data/asvs_tagged.jsonl` (345 requirements) is committed and is what the benchmark code falls back to when `asvs_v5.jsonl` is missing. Semgrep needs its own virtualenv and `SEMGREP_BIN` set (README, "Run on the host", step 2).

## 3. The configurations and the exact settings that were measured

All verification runs used the **frozen 60-item test split** (`benchmark/verification/test/`). The agent model was `gemini-3.5-flash-lite` and the verifier model was `gemini-3.1-flash-lite`. Pass them explicitly, because the repository defaults in `securespec/config.py` differ:

```powershell
$M = @("--model", "gemini-3.5-flash-lite", "--verifier-model", "gemini-3.1-flash-lite")
```

| Configuration | Command (one run) | Decision setting | Pause | Result file |
|---|---|---|---|---|
| B1 Semgrep only | `python -m scripts.eval_verification --split test --system B1 --write docs/results_verification_test_b1.md` | n/a | n/a (no API calls) | `results_verification_test_b1.md/.json` |
| B2 one LLM prompt | `python -m scripts.eval_verification --split test --system B2 --pause 15 $M --write docs/results_verification_test_b2.md` | v1 | 15 | `..._b2.*` |
| B3 Semgrep + one prompt | same with `--system B3` | v1 | 15 | `..._b3.*` |
| A1 S without repository retrieval | same with `--system A1` | v1 | 15 | `..._a1.*` |
| A2 S without validator and verifier | same with `--system A2` | v1 | 15 | `..._a2.*` |
| A3 S forced binary | same with `--system A3` | v1 | 15 first pass, 40 on resumes | `..._a3.*` |
| S run 2 (real requirement wording) | same with `--system S` | v1 | 40 first, 15 on resume | `results_verification_test_s_run2_reqtext.*` |

Decision v1 means `INERT_EVIDENCE_CHECK=false` in `.env` (the default in `.env.example` is `true`, which is decision v2). **Every measured row except the prompt-injection run uses v1.** S under v2 was **not run**. Every result row carries the flag `decided:v1` or `decided:v2`, so you can check which was used.

Notes that matter for a rerun:

- **Requirement wording.** Until commit `cd164dd` the benchmark gave every LLM system only the ASVS id as requirement text. S run 1 was measured that way. B2, B3, A1 to A3 and S run 2 use the real ASVS wording (flag `reqtext:catalog`). S run 1 and S run 2 are different configurations.
- **Checkpoints and resume.** A run writes a checkpoint (`*.progress.jsonl`, git-ignored). `--resume` re-runs only rows that ended in an API error. A second run without `--resume` refuses to overwrite a checkpoint; `--restart` keeps the old one as `.bak`. `--stop-after-errors N` stops after N consecutive API errors.
- **Quota.** On the free tier the agent model allowed 500 requests per day per project (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`). A full S run needs several hundred calls. Plan one configuration per day, or use a billing-enabled key.
- **S run 1** was resumed after a checkpoint was deleted by mistake; 49 of its 60 rows were recovered from a console log (flag `recovered_from_console_log`). It cannot be reproduced row by row. Treat it as a historical result, not a reproducible one (`docs/results_index.md`).
- **Frozen test set.** The hash manifest `benchmark/verification/test.manifest.json` lists a SHA-256 for each of the 60 item files. `eval_verification.py` refuses to run if any item has changed. Do not run `scripts.freeze_benchmark` unless you intend to freeze a new set.
- **Never tune on the test split.** Prompts, rules and thresholds were set on the 20 dev items. Any change made after seeing test results is a new configuration and must be reported next to the old numbers.

Other measured items and how to regenerate them:

| Item | Command | Needs key | Result file |
|---|---|---|---|
| Retrieval on 17 dev descriptions | `python -m scripts.eval_retrieval --write docs/results_retrieval.md` | no (loads local embedding models) | `docs/results_retrieval.md` |
| Derivation on 50 descriptions | `python -m scripts.eval_derivation --errors --write docs/results_derivation.md` (retry of failed judge batches: add `--retry-failed-judge`) | yes | `docs/results_derivation.md`, `..._attempt2.md`, `results_derivation_misses.md` |
| Prompt injection, real models | `$env:INERT_EVIDENCE_CHECK="true"; python -m scripts.run_injection_live --pause 15 --write docs/results_injection_live.md` | yes | `docs/results_injection_live.md`, `..._attempt2.md` |
| Prompt injection, offline (42 cases) | `python -m pytest -q tests/test_verify_agent.py tests/test_verify_injection_extra.py` | no | `docs/prompt_injection.md` |
| Rating of 30 judge decisions by two AI raters | `python -m scripts.rating_sample --seed 4009 --hold-dir ..\shipit_rating_hold`, then `python -m scripts.rate_with_gemini --part a --items docs/human_rating/items_part_a.json --model gemini-3.1-flash-lite` (and `--part b` with the Part B items file that `rating_sample` writes into the hold folder), then `python -m scripts.compute_kappa --e1 docs/human_rating/ratings_e1.csv --e2 docs/human_rating/ratings_e2.csv --key docs/human_rating/judge_key.csv --write docs/human_rating/results_rating.md` | yes (e2) | `docs/human_rating/results_rating.md` |

The rating sample's judge key (`docs/human_rating/judge_key.csv`) is kept off GitHub on purpose (git-ignored), so it exists only on the machine that drew the sample; without it `compute_kappa` cannot be rerun, but the saved ratings, the sample manifest and the raw e2 prompts and responses are in `docs/human_rating/`. Rater e1 is Claude (`claude-sonnet-5-5`); it wrote its ratings itself in one pass with no API call (`docs/human_rating/rater_e1.json`), so there is no script that regenerates `ratings_e1.csv`. Rater e1 had read project code and documents earlier in the same session (stated in `rater_e1.json`).

## 4. Offline steps (no key, no quota)

These regenerate the tables from the saved result files. They are the quickest way to check that the numbers in the paper match the repository.

```powershell
python -m pytest -q                                   # offline test suite
ruff check .
python -m scripts.make_comparison                     # side-by-side table from the .json result files
python -m scripts.rescore_answerable                  # answerable-only (52 item) re-score, no API calls
python -m scripts.make_product_eval                   # latency, cost and failure tables from the checkpoints
```

`make_comparison` and `make_product_eval` also read the per-row checkpoints (`*.progress.jsonl`), which are git-ignored and exist only on the machine that ran the evaluation. Without them, the error-row counts and some latency numbers cannot be recomputed from a fresh clone. The `.json` result files in `docs/` are committed and are enough for the metric tables and the answerable-only re-score.

## 5. Running the whole product

Local stack (README, "Running with Docker Compose"):

```powershell
docker compose up --build
# UI http://127.0.0.1:8501    API http://127.0.0.1:8000/health and /ready
```

On the host, with only the database and Redis in Docker: README, "Run on the host". On Windows the worker needs `--pool=solo` and the database and Redis URLs need `127.0.0.1` instead of `localhost`.

GitHub App integration test: `docs/github_app_review_checklist.md` (setup) and `docs/github_app_review.md` (what was run and what was recorded).

## 6. What cannot be reproduced exactly

| Item | Why |
|---|---|
| Any metric to the third decimal | single runs, non-deterministic model output, 60 items (one row changes accuracy by 0.017) |
| S run 1 row by row | 49 of 60 rows were recovered from a console log |
| Costs of B2 and B3 | their calls bypass the cost meter; the result files show 0.000, which means "not counted" |
| Dollar costs in general | estimated from token counts at list prices; the key was on the free tier, so nothing was billed |
| Latency | measured on one Windows laptop with a free-tier quota; one run |
| The Gemini tier during each run | the owner replaced the key partway through some runs; the tier of the replacement key was not confirmed |
| The live GitHub App test | needs your own GitHub App, an allowed test repository and a public URL for the webhook |
| Labels of the 60 test items | drafted by an AI assistant and confirmed by exploit tests (`tests/test_benchmark_exploits.py`); no independent human labelled them, so there is no inter-annotator agreement |

## 7. Where each number lives

`docs/results_index.md` lists every number and the file it comes from. A number that is not in that index must not be quoted.
