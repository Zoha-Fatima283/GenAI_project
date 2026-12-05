# Ship It? Security requirements for Python/FastAPI features

[![CI](https://github.com/Zoha-Fatima283/GenAI_project/actions/workflows/ci.yml/badge.svg)](https://github.com/Zoha-Fatima283/GenAI_project/actions/workflows/ci.yml)

Ship It? reads a feature description and the Python/FastAPI code (or GitHub pull request) that implements it. It derives the **OWASP ASVS 5.0.0** requirements that apply to that feature, asks the developer to confirm them, and then checks each confirmed requirement against the code and its repository context. Every requirement gets one verdict, with quoted evidence:

| Verdict | Meaning |
|---|---|
| **Satisfied** | Positive evidence of a correct control was found and nothing contradicts it. |
| **Violated** | Validated evidence shows the required control is missing or wrong. |
| **Insufficient Evidence** | The decisive code could not be found or validated, or the sources conflict. This is not a pass. |

Design rule: the model proposes facts and judgements. Only deterministic code validates the evidence, decides the final verdict, and talks to GitHub. The tool never changes code. As a GitHub App it posts comment-only reviews.

This is a course project for **AI-4009 Generative AI, FAST-NUCES Islamabad, Assignment 4**. It is a review aid, not a penetration test. Satisfied is not a guarantee, and Insufficient Evidence needs a human.

## Team

| Member | Roll no. | Area |
|---|---|---|
| `<name>` | `<roll no.>` | `<area>` |
| `<name>` | `<roll no.>` | `<area>` |
| `<name>` | `<roll no.>` | `<area>` |

## Contents

1. [Architecture](#architecture)
2. [Prerequisites](#prerequisites)
3. [Configuration](#configuration)
4. [Run with Docker Compose](#run-with-docker-compose)
5. [Run on the host (db and redis in Docker)](#run-on-the-host-db-and-redis-in-docker)
6. [Using the app](#using-the-app)
7. [GitHub App and pull request review](#github-app-and-pull-request-review)
8. [Tests and checks](#tests-and-checks)
9. [Evaluation](#evaluation)
10. [Deployment](#deployment)
11. [Current status](#current-status-2026-12-05)
12. [Repository layout](#repository-layout)
13. [AI tool declaration](#ai-tool-declaration)
14. [Security](#security)

## Architecture

```mermaid
flowchart LR
    Dev[Developer] --> UI[Streamlit UI :8501]
    GH[GitHub: pull request webhook] -->|signed POST /webhooks/github| API
    UI -->|HTTP, X-API-Key| API[FastAPI API :8000]
    API --> PG[(PostgreSQL + pgvector, Alembic)]
    API -->|enqueue| R[(Redis)]
    R --> W[Celery worker]
    W --> PG
    W --> SG[Semgrep, own virtualenv]
    W --> GM[Gemini via google-genai]
    W --> RET[Retrieval: BM25 + bge-small embeddings + reranker]
    W -->|COMMENT review| GH
```

| Part | What it does | Where |
|---|---|---|
| FastAPI API | Creates runs, serves reports, receives the GitHub webhook, checks the API key and limits | `securespec/service/` |
| Celery worker | Runs derivation and verification jobs, posts the review | `securespec/service/worker.py`, `jobs.py` |
| Redis | Job queue between API and worker | `docker-compose.yml` |
| PostgreSQL 16 (pgvector image) | Stores runs, events, findings, feedback. Schema changes go through Alembic | `migrations/`, `alembic.ini` |
| Streamlit UI | Analyse, confirm requirements, report, dashboard. Talks to the API over HTTP only | `securespec/ui/` |
| Semgrep | Rule-based evidence (19 ASVS-mapped rules with fixtures), run from its own virtualenv | `securespec/verify/rules/`, `requirements-semgrep.txt` |
| Gemini (google-genai) | Capability extraction, applicability judge, verification agent, independent verifier | `securespec/llm.py`, `securespec/verify/` |
| Retrieval | BM25 and dense retrieval (`BAAI/bge-small-en-v1.5`) fused with RRF, then a cross-encoder reranker | `securespec/retrieval.py`, `rerank.py` |
| GitHub App | Reads the pull request, posts one COMMENT review | `securespec/github_client/` |

More detail: [docs/architecture.md](docs/architecture.md), [docs/verification.md](docs/verification.md), [docs/service.md](docs/service.md).

## Prerequisites

| Tool | Version | Source |
|---|---|---|
| Python | 3.14 | Dockerfiles and CI use 3.14; `ruff.toml` targets `py314` |
| Docker Desktop (with Compose) | not verified (no version is pinned in the repo) | `docker-compose.yml` |
| Git | not verified | |
| A Gemini API key | from [Google AI Studio](https://aistudio.google.com/) | `GEMINI_API_KEY` |

Use a personal Google account for the key. Organisation accounts often have the Gemini API disabled.

The ASVS requirement data is not fully committed. `data/asvs_tagged.jsonl` is in the repository. `data/asvs_v5.jsonl` and `data/asvs_embeddings.npz` are git-ignored, and the code reads `data/asvs_v5.jsonl` (`securespec/asvs_index.py`). Build it once:

```powershell
git clone --depth 1 https://github.com/OWASP/ASVS.git ..\ASVS
python scripts/import_asvs.py <path-to-ASVS-5.0-CSV> --show-columns   # check the column names first
python scripts/import_asvs.py <path-to-ASVS-5.0-CSV>                  # writes data/asvs_v5.jsonl
```

The path of the ASVS 5.0 CSV inside the OWASP repository is not verified here. The first retrieval run downloads the embedding model and caches the embeddings in `data/asvs_embeddings.npz`.

## Configuration

1. Copy the example file. In PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Edit `.env` and fill in the values you need. Use placeholders like `<your-gemini-key>` in your notes, never real keys in files you share.

`.env` is listed in `.gitignore` and is never committed. If a key is ever exposed, revoke it and create a new one. Removing it from the latest commit is not enough, because git history keeps it.

Variables from [.env.example](.env.example):

| Name | Purpose | Required? |
|---|---|---|
| `GEMINI_API_KEY` | Key for the Gemini API | Required |
| `LLM_PROVIDER` | Provider name (`gemini`) | Optional |
| `LLM_MODEL` | Model for derivation stages | Optional (example value in the file) |
| `VERIFY_MODEL` | Model for the verification agent | Optional (example value in the file) |
| `VERIFIER_MODEL` | Model for the independent verifier pass | Optional (example value in the file) |
| `DATABASE_URL` | SQLAlchemy URL of PostgreSQL. Compose overrides it for the containers | Required |
| `REDIS_URL` | Redis URL for the job queue. Compose overrides it for the containers | Required |
| `SERVICE_API_KEY` | Key the UI and scripts send in `X-API-Key` | Required in production, optional in development |
| `GITHUB_TOKEN` | Personal-token fallback for GitHub. Keep empty when using the App | Optional |
| `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY_PATH`, `GITHUB_INSTALLATION_ID` | GitHub App identity. With all three the worker uses the App | Optional (pull request mode) |
| `GITHUB_WEBHOOK_SECRET` | Secret for the `X-Hub-Signature-256` check | Optional (webhook mode) |
| `GITHUB_ALLOWED_REPOS` | Comma-separated `owner/repo` list allowed to trigger runs by webhook. Empty means none | Optional |
| `PUBLIC_URL` | Base URL of the UI, used in review links | Optional |
| `VERIFIER` | Verifier entry point (`securespec.verify:verify_requirement`) | Optional |
| `RUN_TIMEOUT_S`, `DERIVE_TIMEOUT_S`, `VERIFY_WORKERS` | Time limits and parallelism | Optional |
| `ENVIRONMENT` | `development` or `production`. Production refuses to start without `SERVICE_API_KEY`, `GEMINI_API_KEY` and `AUTO_CREATE_TABLES=false` | Optional |
| `AUTO_CREATE_TABLES` | `true` creates tables at start (development). `false` in production: run `alembic upgrade head` | Optional |
| `RATE_LIMIT_PER_MINUTE` | Request rate limit | Optional |
| `INERT_EVIDENCE_CHECK` | `true` is decision v2. `false` reproduces decision v1 (see [docs/results_index.md](docs/results_index.md)) | Optional |
| `RUN_COST_CAP_USD`, `DAILY_COST_CAP_USD` | Spending caps per run and per day | Optional |
| `PRICE_IN_PER_M`, `PRICE_OUT_PER_M` | Token prices used for the cost estimate. Recheck when you change model ([docs/pricing_check.md](docs/pricing_check.md)) | Optional |
| `TRUST_PROXY_HEADERS` | `true` only behind the bundled Caddy proxy | Optional |

Do not set `SEMGREP_BIN` for Docker Compose. The image provides it, and an empty value in `.env` would hide it. For the production compose file, `POSTGRES_PASSWORD` and `DOMAIN` are also needed.

Model names and access change over time. Run `python -m scripts.check_gemini`. It lists the models and sends one tiny request to each configured model, printing `ok` or the HTTP code. `python -m scripts.check_env` checks the configuration without printing any value.

## Run with Docker Compose

This starts PostgreSQL, Redis, the API, the worker and the UI. All ports are bound to `127.0.0.1`.

1. Clone the repository and enter it.

   ```powershell
   git clone https://github.com/Zoha-Fatima283/GenAI_project.git
   cd GenAI_project
   ```

2. Build the ASVS data file once (see [Prerequisites](#prerequisites)). `./data` is mounted into the containers.
3. Copy `.env.example` to `.env` and set `GEMINI_API_KEY`. Set `SERVICE_API_KEY` if you want the API protected.

   ```powershell
   Copy-Item .env.example .env
   ```

4. Build and start.

   ```powershell
   docker compose up --build
   ```

   The first start downloads the embedding model into the `hfcache` volume.

5. Open the services.

   | What | URL |
   |---|---|
   | UI | http://127.0.0.1:8501 |
   | API readiness | http://127.0.0.1:8000/ready |
   | API health | http://127.0.0.1:8000/health |
   | Interactive API docs (development only) | http://127.0.0.1:8000/docs |

6. Check health.

   ```powershell
   curl.exe -s http://127.0.0.1:8000/health
   curl.exe -s http://127.0.0.1:8000/ready
   ```

7. Look at the logs of one service (service names are `db`, `redis`, `api`, `worker`, `ui`).

   ```powershell
   docker compose logs -f worker
   ```

8. Database migrations. With `AUTO_CREATE_TABLES=true` (the default in `.env.example`) the tables are created at start. With `AUTO_CREATE_TABLES=false`, run Alembic inside the API container. [docs/runbook.md](docs/runbook.md) shows this command with the production compose files:

   ```powershell
   docker compose exec api alembic upgrade head
   ```

9. Stop. `down` removes the containers and network but keeps the data volumes. Do not add `-v` unless you want to delete the database.

   ```powershell
   docker compose down
   ```

## Run on the host (db and redis in Docker)

Use this to run the API, worker and UI from your own Python environment. Run each numbered block in its own PowerShell window, from the repository root.

1. One time: create the virtual environment and install the dependencies.

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt -r requirements-ui.txt
   Copy-Item .env.example .env
   ```

   Set `GEMINI_API_KEY` in `.env`. If PowerShell blocks `Activate.ps1`, skip it and call `.\.venv\Scripts\python.exe` instead of `python` in every command below.

2. One time: Semgrep lives in its own virtualenv because its pinned dependencies conflict with the service. This is how CI and the Docker image do it ([.github/workflows/ci.yml](.github/workflows/ci.yml)). The folder name below is an example, and the exact executable path on Windows is not verified here:

   ```powershell
   python -m venv .venv-semgrep
   .\.venv-semgrep\Scripts\pip install -r requirements-semgrep.txt
   $env:SEMGREP_BIN = (Resolve-Path .\.venv-semgrep\Scripts\semgrep.exe).Path
   ```

   Set `SEMGREP_BIN` in the window that runs the worker.

3. Start only the database and Redis.

   ```powershell
   docker compose up -d db redis
   docker ps --format "{{.Names}} {{.Status}}"
   ```

   Wait until both show `(healthy)`.

4. In every window below, first point `DATABASE_URL` and `REDIS_URL` at `127.0.0.1`. On some Windows and Docker setups `localhost` resolves to `::1` first, and the connection then waits forever. This changes only the current window, not `.env`:

   ```powershell
   foreach ($n in "DATABASE_URL","REDIS_URL") {
     $v = ((Get-Content .env | Where-Object { $_ -match "^$n=" } | Select-Object -First 1) -replace "^$n=","" -replace '\s+#.*$','').Trim().Trim('"').Trim("'")
     Set-Item "Env:$n" ($v -replace "@localhost:","@127.0.0.1:" -replace "//localhost:","//127.0.0.1:")
   }
   ```

   If you paste it as one line, keep the `;` separators, or PowerShell reports a parse error.

5. Window 1: the API.

   ```powershell
   python -m uvicorn securespec.service.main:app --host 127.0.0.1 --port 8000
   ```

6. Window 2: the worker. `--pool=solo` is needed on Windows, because Celery's default process pool does not work there.

   ```powershell
   python -m celery -A securespec.service.worker worker --loglevel=INFO --concurrency=1 --pool=solo
   ```

   It is ready when the log shows `celery@... ready.` and lists the tasks `securespec.derive_run` and `securespec.verify_run`. The first task can take about two minutes because the embedding model loads.

7. Window 3: the UI. It reads `SHIPIT_API_URL` and `SERVICE_API_KEY` from its environment, not from `.env`.

   ```powershell
   $env:SHIPIT_API_URL = "http://127.0.0.1:8000"
   $env:SERVICE_API_KEY = "<your-service-api-key>"     # only if the API is protected
   python -m streamlit run securespec/ui/app.py --server.port 8501
   ```

   Open http://127.0.0.1:8501.

8. Check the API.

   ```powershell
   curl.exe -s http://127.0.0.1:8000/ready
   ```

9. Stop each process with Ctrl+C. Stop the containers with `docker compose stop db redis` (they stay, with data) or `docker compose down` (containers removed, data volumes kept).

## Using the app

The page has two views, **Analyse** and **Dashboard**, and every Analyse screen shows "Step n of 4" (Analyse, Confirm, Verify, Report).

1. Read the privacy notice and tick **I understand and accept this**. Your description and code are sent to the Gemini API.
2. Write what the feature does under **What does the feature do? (plain language)**. At least 10 characters are needed.
3. Under **Code to check**, choose **Paste a Python/FastAPI file** (one file, up to 200 lines) or **GitHub pull request URL**.
4. Choose the **ASVS level to verify against**. Optionally add assumptions, one per line. Assumptions are shown in the report but are never treated as evidence.
5. Click **Derive requirements**. The page shows "Working" and updates by itself.
6. On **Confirm the requirements to verify**, review the Mandatory and Recommended requirements. Each shows why it applies and the phrase from your description that triggered it. Tick or untick them, or use **Promote**, **Demote** or **Remove**. At most 12 can be confirmed. Nothing is verified until you click **Confirm and verify**.
7. Read the **Report**: one card each for Violated, Insufficient Evidence and Satisfied, then one section per finding with the explanation and the quoted evidence. Use the feedback buttons on a finding. **Download report (Markdown)** and **Download report (JSON)** are available. **Delete this run and its data** removes the run.

More: [docs/user_guide.md](docs/user_guide.md).

## GitHub App and pull request review

In pull request mode the worker reads the pull request through a GitHub App and posts **one review with event COMMENT**. The client cannot approve, request changes or edit code.

Setup, in short (the full checklist is [docs/github_app_review_checklist.md](docs/github_app_review_checklist.md)):

1. Create the GitHub App with permissions Pull requests (read and write) and Contents (read), and subscribe it to the **Pull request** event. The API creates a run for the actions `opened`, `reopened` and `ready_for_review`, and only for repositories in `GITHUB_ALLOWED_REPOS`.
2. Set the webhook URL to `https://<your-public-host>/webhooks/github` (route `POST /webhooks/github`), content type `application/json`, with a secret equal to `GITHUB_WEBHOOK_SECRET`.
3. For local testing, expose port 8000 with an ngrok tunnel and use its HTTPS address as the host above. A free ngrok address changes when ngrok restarts, and then the App's webhook URL must be updated. The exact ngrok command and the static-domain setup are not stored in this repository (not verified here).
4. Put the App values in `.env` (names only here): `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY_PATH`, `GITHUB_INSTALLATION_ID`, `GITHUB_WEBHOOK_SECRET`, `GITHUB_ALLOWED_REPOS`, and optionally `PUBLIC_URL`. Keep `GITHUB_TOKEN` empty so the review is clearly posted by the App. The private key file stays outside the repository.
5. A webhook creates a run, and the worker derives the requirements. Verification starts only after a person confirms the requirements in the UI or with `POST /runs/{id}/confirm`. When the run finishes and `post_review` is on, the worker posts the review once.

Integration test: run `3c5b3962` analysed pull request #2 of a small synthetic test repository, and the App posted one COMMENT review on it. This was an integration test with the **override model `gemini-3.1-flash-lite`, not the evaluated configuration**, on one synthetic pull request. It shows that the path works. It is **not an accuracy result**. Details, including the first attempt that failed on a client bug that has since been fixed, and what could not be recorded: [docs/github_app_review.md](docs/github_app_review.md).

## Tests and checks

CI ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs on pushes to `main` and on pull requests, in three jobs: `test`, `compose` and `audit`.

| Job | What it runs |
|---|---|
| `test` | `ruff check securespec tests scripts migrations benchmark`, then Semgrep rule tests, then `pytest -q --cov=securespec` with an empty `GEMINI_API_KEY`, then `alembic upgrade head && alembic check` on SQLite |
| `compose` | `docker compose config -q` for the plain and the production files, then builds both Docker images |
| `audit` | `pip-audit` on `requirements.txt` and `requirements-ui.txt` |

Run the same checks locally, from the repository root with the virtual environment active:

```powershell
pip install -r requirements-dev.txt
$env:GEMINI_API_KEY = ""
python -m pytest -q
ruff check .
ruff check securespec tests scripts migrations benchmark   # the exact CI scope
& $env:SEMGREP_BIN --test --metrics=off securespec/verify/rules
```

`scripts/dev.ps1` wraps these (`.\scripts\dev.ps1 test`, `lint`, `semgrep`, `all`). The tests are offline and need no API key. This README states no test count, because counts change with every change.

## Evaluation

The numbers live in the result files, not here. [docs/results_index.md](docs/results_index.md) lists every number and the file it comes from. Nothing should be quoted that is not in that index.

- **Frozen test set:** 60 items in `benchmark/verification/test/`, frozen with a hash manifest before the first run. It has 26 tasks, each a vulnerable and a secure version of the same feature (52 items), plus 8 deliberately incomplete items whose correct label is Insufficient Evidence. A separate 20-item dev set was used to build and tune the verifier ([benchmark/verification/README.md](benchmark/verification/README.md)).
- **Configurations:**
  - **S**: the full tool.
  - **B1**: Semgrep only.
  - **B2**: one LLM prompt.
  - **B3**: Semgrep plus one LLM prompt.
  - **A1**: S without repository retrieval.
  - **A2**: S without the evidence validator and the independent verifier.
  - **A3**: S forced to a binary verdict (no Insufficient Evidence).
- **Where to look:** side-by-side table [docs/results_comparison_test.md](docs/results_comparison_test.md); error analysis [docs/error_analysis_test_s_run1.md](docs/error_analysis_test_s_run1.md); product evaluation [docs/results_product_eval.md](docs/results_product_eval.md); retrieval [docs/results_retrieval.md](docs/results_retrieval.md); derivation [docs/results_derivation.md](docs/results_derivation.md); prompt injection [docs/prompt_injection.md](docs/prompt_injection.md); model card [docs/ai_card.md](docs/ai_card.md).
- **Limits:** one run per configuration, so run-to-run variance is not measured. The Gemini tier at the time of each run is not recorded in this README.

**Limitation that applies to every verification and derivation number:** the test items and their labels were drafted by an AI assistant and confirmed by exploit tests. They were **not** labelled by independent humans, so there is no inter-annotator agreement and no kappa. The derivation gold lists are AI-labelled too, and the judge ratings in [docs/human_rating/](docs/human_rating/) are between two AI raters. See the provenance section of [docs/results_index.md](docs/results_index.md).

## Deployment

### Live deployment

URL: TBD (to be filled after deployment)

How it is deployed once known: TBD. The repository contains the intended setup: a production compose file with a TLS proxy (`compose.prod.yml`, `deploy/Caddyfile`) and a deploy workflow (`.github/workflows/deploy.yml`) that needs repository secrets. None of it has been run against a real server. See [docs/deployment_status.md](docs/deployment_status.md) and the Production section of [docs/runbook.md](docs/runbook.md).

## Current status (2026-12-05)

Done:

- Requirement derivation (capability extraction, hybrid retrieval, reranker, applicability judge, classifier), developer confirmation, and the verification pipeline with Semgrep rules, evidence validator, decision rules, agent and independent verifier.
- FastAPI service, Celery worker, PostgreSQL with Alembic migrations, Streamlit UI, dashboard, feedback buttons, hardening (limits, redaction, cost caps, production checks).
- The 60-item frozen test set and the measured configurations listed in [docs/results_index.md](docs/results_index.md).
- GitHub client with a comment-only review, and one real review posted on a synthetic pull request by the GitHub App ([docs/github_app_review.md](docs/github_app_review.md)).
- CI with `test`, `compose` and `audit` jobs.

Open:

- Pull request #16 (a Dependabot update of sentence-transformers) and pull request #18 (single-container Hugging Face Space) are open on purpose and not merged.
- The GitHub App test with the evaluated model `gemini-3.5-flash-lite` has not been run.
- No public deployment. No real usability sessions ([docs/usability_protocol.md](docs/usability_protocol.md) is a protocol only).
- [docs/results_index.md](docs/results_index.md) still has a row that lists the GitHub App test as not done. It was written before that test.

Known limitations:

- Python/FastAPI only. The tool reads the snapshot it is given, not the running system. Code it cannot read, authorisation spread over files that were not supplied, and business-logic flaws can lead to wrong results in both directions.
- Labels are AI-drafted (see [Evaluation](#evaluation)).
- Sending code to a hosted model means it leaves your machine. The UI shows a notice before use.

## Repository layout

```text
securespec/            Python package
  context/             Repository context retriever
  github_client/       GitHub App client: pull request reading, COMMENT review, webhook signature check
  service/             FastAPI app, Celery worker, jobs, database models, hardening
  ui/                  Streamlit interface, theme, API client
  verify/              Semgrep runner and rules, evidence validator, decision rules, agent, verifier, benchmark code
scripts/               Data import, evaluation, environment checks (check_gemini.py, check_env.py), dev.ps1
tests/                 pytest suite (offline, no API key needed)
benchmark/             Derivation and verification datasets, including the frozen test split
migrations/            Alembic migrations (alembic.ini at the root)
docs/                  Results, runbook, user guide, AI card, component notes
data/                  asvs_tagged.jsonl (committed); other ASVS data files are generated and git-ignored
docker/initdb/         PostgreSQL init script (pgvector extension)
deploy/                Caddyfile for the production proxy
usability/, usability_build/   Usability test sheets and materials
.github/workflows/     ci.yml, deploy.yml
Dockerfile, Dockerfile.ui, docker-compose.yml, compose.prod.yml
```

## AI tool declaration

Which AI tools were used to build the project, how they show in the commit history, and what they were used for is declared in [docs/ai_tool_declaration.md](docs/ai_tool_declaration.md). The test items and labels were drafted by an AI assistant (see [Evaluation](#evaluation)).

## Security

- No secret is committed. `.env` is git-ignored, and the pre-commit configuration blocks `.env` files and private keys ([.pre-commit-config.yaml](.pre-commit-config.yaml)). A secret scan of the whole history found no real secret, and the 20 test-fixture findings are explained in [.gitleaksignore](.gitleaksignore) and [docs/security_scan.md](docs/security_scan.md).
- Keys are read from the environment, redacted from logs, and refused at start-up in production if missing.
- To report a vulnerability, open a private security advisory on the GitHub repository. Do not open a public issue. See [SECURITY.md](SECURITY.md).

Contributing rules: [CONTRIBUTING.md](CONTRIBUTING.md). Changes: [CHANGELOG.md](CHANGELOG.md). The ASVS requirement text comes from the [OWASP Application Security Verification Standard](https://github.com/OWASP/ASVS) 5.0.0, licensed CC BY-SA 4.0. This repository has no LICENSE file.
