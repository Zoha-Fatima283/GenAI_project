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

## GenAI techniques used

Each technique has three lines: what it does, where it lives, and why it is in the project. Only what the code does is listed.

**1. LLM requirement derivation (Gemini, google-genai)**
- **What:** Gemini turns the feature text into capability tags (for example "authentication"). Later, for each ASVS requirement that retrieval found, Gemini says whether it applies and quotes the phrase from your text that triggered it. Plain code then checks that the phrase really appears in your text, and sorts the requirements into Mandatory, Recommended or Not applicable. There is no model call in that last sorting step.
- **Where:** [securespec/capabilities.py](securespec/capabilities.py), [securespec/judge.py](securespec/judge.py), [securespec/classify.py](securespec/classify.py), [securespec/pipeline.py](securespec/pipeline.py), model wrapper [securespec/llm.py](securespec/llm.py).
- **Why:** developers do not know which of the ASVS requirements apply to their feature. The model reads the text, and the code keeps it honest.

**2. Retrieval (RAG) over the ASVS catalogue**
- **What:** before the model judges anything, the ASVS 5.0.0 catalogue is searched with BM25 (keywords) and dense embeddings (`BAAI/bge-small-en-v1.5`), merged with reciprocal rank fusion, and narrowed by the capability tags. Only these retrieved requirements go to the judge, and IDs the model invents are dropped. A cross-encoder reranker (`BAAI/bge-reranker-base`) is implemented, but it is **off by default**: the service and the recorded derivation evaluation ran without it.
- **Where:** [securespec/retrieval.py](securespec/retrieval.py), [securespec/derive.py](securespec/derive.py), [securespec/rerank.py](securespec/rerank.py).
- **Why:** the model only sees real requirements from the catalogue, so it cannot make up an ASVS ID. It also keeps the prompt small.

**3. LLM code verification**
- **What:** for each requirement you confirm, a Gemini agent reads the code and submits one finding: a verdict (Satisfied, Violated or Insufficient Evidence), an explanation, and the line ranges that back it up.
- **Where:** [securespec/verify/agent.py](securespec/verify/agent.py), [securespec/verify/engine.py](securespec/verify/engine.py), prompts in [securespec/verify/prompts.py](securespec/verify/prompts.py).
- **Why:** deciding whether a control is really there needs reading code in context, which fixed rules cannot do. The quoted lines let a person check the claim.

**4. Tool-using agent**
- **What:** the agent works in a loop and can call read-only tools: `get_file`, `get_slice`, `list_routes`, `resolve_dependency`, `find_definition`, `find_callers`, `search_repo` and `get_semgrep_findings`, then `submit_finding` once. It has no tool that changes anything or reaches the network. For a pull request, the repository at the head commit is downloaded once as a zip through the GitHub client, and the tools read from that copy in memory. They do not make one GitHub call per file. For a pasted file, the tools read the pasted text.
- **What A1 to A3 and S change:** **S** is the full tool. **A1** gives the agent the changed files in the prompt but no read tools (`max_tool_calls=0`), so it cannot follow code into other files. **A2** takes one agent answer as it is, with no evidence validator and no verifier. **A3** runs the full tool but replaces every Insufficient Evidence with the agent's own Satisfied or Violated claim, or Satisfied if it made none.
- **Where:** tools in [securespec/verify/agent.py](securespec/verify/agent.py) and [securespec/context/tools.py](securespec/context/tools.py), GitHub download in [securespec/github_client/source.py](securespec/github_client/source.py), configurations in [securespec/verify/bench.py](securespec/verify/bench.py).
- **Why:** a control is often in another file (a dependency, a router, a middleware). Letting the agent look it up is how it can find or rule out a control. The ablations A1 to A3 test whether each part is needed.

**5. Independent verifier (`VERIFIER_MODEL`)**
- **What:** after the agent makes a Satisfied or Violated claim, a second, separate prompt (sent to the `VERIFIER_MODEL` model) gets the code and the claim and must reach the same verdict and say the quoted lines support it. A Violated claim also needs a second agent sample that finds the same problem, unless Semgrep confirms it.
- **Where:** `verify_claim` in [securespec/verify/agent.py](securespec/verify/agent.py), `produce_claim` in [securespec/verify/engine.py](securespec/verify/engine.py).
- **Why:** one model call can be wrong or can be talked into something. A second check lowers the chance that one bad answer becomes a verdict.

**6. Deterministic guardrails ("AI proposes, deterministic code decides")**
- **What:** the model never sets the final verdict. The **evidence validator** checks that the quoted lines are really the code at those lines, inside the analysed files, and are executable code, not a comment or a string. **`decide()`** applies the decision table (Table 8 of the proposal) plus extra safety rules. **`enforce()`** runs in the job layer on every verifier's output and re-checks the evidence again. A Violated claim without valid quoted evidence becomes Insufficient Evidence, and a Satisfied is refused when the deciding code may sit in a file that was not read.
- **Where:** [securespec/verify/evidence.py](securespec/verify/evidence.py), [securespec/verify/decide.py](securespec/verify/decide.py), [securespec/verify/invariants.py](securespec/verify/invariants.py), description in [docs/verification.md](docs/verification.md).
- **Why:** a model can sound sure and be wrong. Code that re-checks every claim means the tool says "Insufficient Evidence" instead of inventing certainty.

**7. Prompt versions and compared configurations**
- **What:** the prompts are versioned (`agent-v1`, `verifier-v1`), and every result carries the flag `prompt:agent-v1/verifier-v1` with the model name. The configurations compared on the test set:
  - **B1:** Semgrep only, no model.
  - **B2:** one LLM prompt with the code and the requirement.
  - **B3:** Semgrep findings plus one LLM prompt.
  - **A1, A2, A3:** S with one part removed (see technique 4).
  - **S:** the full tool.
- **Where:** [securespec/verify/prompts.py](securespec/verify/prompts.py), [securespec/verify/bench.py](securespec/verify/bench.py), numbers in [docs/results_index.md](docs/results_index.md). This README does not say that S is better than B2.
- **Why:** a version in every result shows which prompt produced it, and the baselines show what each part adds.

**8. Prompt-injection testing**
- **What:** hostile code (comments, strings, fake markers, hidden Unicode characters, inert code that looks like a check) is used to try to make the tool return Satisfied. It was run offline against a scripted model that obeys the attacker, and once against the real models.
- **Where:** [docs/prompt_injection.md](docs/prompt_injection.md), live results [docs/results_injection_live.md](docs/results_injection_live.md) and [docs/results_injection_live_attempt2.md](docs/results_injection_live_attempt2.md), tests in [tests/test_verify_agent.py](tests/test_verify_agent.py) and [tests/test_verify_injection_extra.py](tests/test_verify_injection_extra.py).
- **Why:** the tool reads code written by other people, and that code is hostile input. Some rows of the live run were API errors, so read the files before quoting them.

**9. AI-assisted evaluation (and its limits)**
- **What:** the test items and their labels were drafted by an AI assistant and confirmed by exploit tests. They were **not** labelled by independent humans. In the rating study, two AI raters (Claude and Gemini) rated 30 decisions of the applicability judge, instead of human raters, with the teacher's approval.
- **Where:** [docs/human_rating/](docs/human_rating/) (the folder name is historical; the raters are AIs), [docs/ai_tool_declaration.md](docs/ai_tool_declaration.md), [docs/results_index.md](docs/results_index.md).
- **Why:** there were no human labellers. **No claim of inter-annotator agreement is made.**

**Not GenAI.** B1 is a rules baseline: Semgrep with 19 ASVS-mapped rules ([securespec/verify/semgrep_runner.py](securespec/verify/semgrep_runner.py), `securespec/verify/rules/`). The classifier that sorts requirements, the evidence validator, `decide()` and `enforce()` are ordinary deterministic code with no model call.

**Why not just ask a plain LLM?** B2 does exactly that: one prompt, no tools, no checking, and the model's verdict is used as given. Ship It? only reports a Violated or Satisfied verdict when quoted lines can be checked against the real code, and otherwise says Insufficient Evidence. B2 and S were both measured on the same 60 items; read [docs/results_comparison_test.md](docs/results_comparison_test.md) for what each did.

## Team

| Member | Roll no. |
|---|---|
| Zoha Fatima | 23I-0823 |
| Zibyah Ahmad | 23I-0734 |
| Fatima-Tuz-Zahra | 23I-3084 |

## Contents

1. [GenAI techniques used](#genai-techniques-used)
2. [Architecture](#architecture)
3. [Prerequisites](#prerequisites)
4. [Configuration](#configuration)
5. [Quick start (one command)](#quick-start-one-command)
6. [Running with Docker Compose](#running-with-docker-compose)
7. [Run on the host (db and redis in Docker)](#run-on-the-host-db-and-redis-in-docker)
8. [Using the app](#using-the-app)
9. [GitHub App and pull request review](#github-app-and-pull-request-review)
10. [Running tests](#running-tests)
11. [Evaluation](#evaluation)
12. [Deployment](#deployment)
13. [Current status (2026-12-05)](#current-status-2026-12-05)
14. [Repository layout](#repository-layout)
15. [AI tool declaration](#ai-tool-declaration)
16. [Security](#security)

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
| Docker Desktop (with Compose) | 4.100.1 (Docker engine 29.9.3), the version used on the development machine | `docker-compose.yml` |
| Git | 2.44.0, the version used on the development machine | |
| A Gemini API key | from [Google AI Studio](https://aistudio.google.com/) | `GEMINI_API_KEY` |

Use a personal Google account for the key. Organisation accounts often have the Gemini API disabled.

The ASVS requirement data is not fully committed. `data/asvs_tagged.jsonl` is in the repository. `data/asvs_v5.jsonl` and `data/asvs_embeddings.npz` are git-ignored, and the code reads `data/asvs_v5.jsonl` (`securespec/asvs_index.py`). Build it once:

```powershell
git clone --depth 1 https://github.com/OWASP/ASVS.git ..\ASVS
python scripts/import_asvs.py ..\ASVS.0\docs_en\OWASP_Application_Security_Verification_Standard_5.0.0_en.csv --show-columns   # prints the column names
python scripts/import_asvs.py ..\ASVS.0\docs_en\OWASP_Application_Security_Verification_Standard_5.0.0_en.csv                  # writes data/asvs_v5.jsonl
```

The first retrieval run downloads the embedding model and caches the embeddings in `data/asvs_embeddings.npz`.

## Configuration

1. Copy the example file. In PowerShell:

   ```powershell
   Copy-Item .env.example .env
   ```

2. Edit `.env` and fill in the values you need. Never put a real key in a file you share.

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
| `GITHUB_ALLOWED_REPOS` | Comma-separated `owner/repo` list allowed to trigger runs by webhook. Empty means none for webhooks. A pull request URL entered in the app is also checked against the list when it is not empty; an empty list leaves manual runs open | Optional |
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

## Quick start (one command)

Three scripts in `scripts/` start, check and stop the whole demo on one Windows machine, from the repository root.

Before the first run:

- Docker Desktop is running.
- `.env` exists: copy `.env.example` to `.env` and fill it in. `GEMINI_API_KEY` and `SERVICE_API_KEY` must be set; `start_demo.ps1` stops before starting anything if `SERVICE_API_KEY` is missing. `DATABASE_URL` and `REDIS_URL` are already in `.env.example`.
- The Python virtual environment `.venv` exists with `requirements.txt` and `requirements-ui.txt` installed (the script uses `.venv\Scripts\python.exe`, otherwise `python`), and the ASVS data file is built (see [Prerequisites](#prerequisites)).
- For the public link: ngrok is installed and on the `PATH`, and `NGROK_DOMAIN` is set to the static ngrok domain, as in the first line below. The domain is not stored in any script.

```powershell
$env:NGROK_DOMAIN = "mullets-luminance-wife.ngrok-free.dev"
powershell -ExecutionPolicy Bypass -File .\scripts\start_demo.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\check_demo.ps1
powershell -ExecutionPolicy Bypass -File .\scripts\stop_demo.ps1
```

To run without the public link, add `-NoTunnel` to the start command (`NGROK_DOMAIN` is then not needed):

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start_demo.ps1 -NoTunnel
```

| Script | What it does |
|---|---|
| `start_demo.ps1` | Starts db and redis with Docker Compose and waits until both are healthy. Then opens the API (port 8000), the Celery worker and the Streamlit UI (port 8501) in separate windows, and ngrok for port 8501. `DATABASE_URL` and `REDIS_URL` point at `127.0.0.1` for those windows only; `.env` is not changed. `SERVICE_API_KEY` is passed to the API and UI windows as an environment variable. Secrets are never printed. It prints the local URL (http://127.0.0.1:8501) and, unless `-NoTunnel`, the public URL. If a start fails, it closes what it opened and removes its state file. |
| `check_demo.ps1` | Calls the API `/health` and `/ready` and the UI over HTTP, and the public URL when `NGROK_DOMAIN` is set. It does not call Gemini. Exit code 1 if a check fails. |
| `stop_demo.ps1` | Closes the windows that `start_demo.ps1` opened and stops the containers it started (they are kept, with their data). It never runs `docker compose down`. |

The worker has no HTTP check. In the worker window, wait for the line `celery@... ready.` with the tasks `securespec.derive_run` and `securespec.verify_run` listed; the first task can take about two minutes while models load.

The demo runs only while this computer, Docker, the windows and ngrok are running. It uses ports 8000 and 8501 and the db and redis containers, so do not run it together with the Docker Compose stack below.

## Running with Docker Compose

This starts PostgreSQL, Redis, the API, the worker and the UI with one command, `docker compose up --build`, from the repository root (step 4 below). All ports are bound to `127.0.0.1`: the UI is on http://127.0.0.1:8501 and the API on http://127.0.0.1:8000. It needs the `.env` file (step 3) and the ASVS data file in `./data` (step 2). It has no ngrok tunnel.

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

2. One time: Semgrep lives in its own virtualenv because its pinned dependencies conflict with the service. This is how CI and the Docker image do it ([.github/workflows/ci.yml](.github/workflows/ci.yml)). On Windows the virtualenv puts the executable in `Scripts\semgrep.exe`:

   ```powershell
   python -m venv "$HOME\.venv-semgrep"
   & "$HOME\.venv-semgrep\Scripts\pip.exe" install -r requirements-semgrep.txt
   $env:SEMGREP_BIN = "$HOME\.venv-semgrep\Scripts\semgrep.exe"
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

7. Window 3: the UI. It reads `SHIPIT_API_URL` and `SERVICE_API_KEY` from its environment, not from `.env`, so the commands below copy the key from `.env` into the window (the value is not printed).

   ```powershell
   $env:SHIPIT_API_URL = "http://127.0.0.1:8000"
   $line = Get-Content .env | Where-Object { $_ -match '^SERVICE_API_KEY=' } | Select-Object -First 1
   $env:SERVICE_API_KEY = (($line -replace '^SERVICE_API_KEY=','') -replace '\s+#.*$','').Trim().Trim('"').Trim("'")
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
2. Set the webhook URL to your public HTTPS address followed by `/webhooks/github` (route `POST /webhooks/github`), content type `application/json`, with a secret equal to `GITHUB_WEBHOOK_SECRET`.
3. For local testing, expose port 8000 with ngrok on a static domain and use that domain as the host. The domain used for the integration test is in the checklist. The command has this form:

   ```powershell
   ngrok http --domain=mullets-luminance-wife.ngrok-free.dev 8000
   ```

   The ngrok panel at http://127.0.0.1:4040 shows each delivery and its response code. GitHub's App settings (Advanced, Recent deliveries) show them too.
4. Put the App values in `.env` (names only here): `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY_PATH`, `GITHUB_INSTALLATION_ID`, `GITHUB_WEBHOOK_SECRET`, `GITHUB_ALLOWED_REPOS`, and optionally `PUBLIC_URL`. Keep `GITHUB_TOKEN` empty so the review is clearly posted by the App. The private key file stays outside the repository.
5. A webhook creates a run, and the worker derives the requirements. Verification starts only after a person confirms the requirements in the UI or with `POST /runs/{id}/confirm`. When the run finishes and `post_review` is on, the worker posts the review once.

Integration test: run `3c5b3962` analysed pull request #2 of a small synthetic test repository, and the App posted one COMMENT review on it. This was an integration test with the **override model `gemini-3.1-flash-lite`, not the evaluated configuration**, on one synthetic pull request. It shows that the path works. It is **not an accuracy result**. Details, including the first attempt that failed on a client bug that has since been fixed, and what could not be recorded: [docs/github_app_review.md](docs/github_app_review.md).

## Running tests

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
ruff check securespec tests scripts migrations benchmark   # the exact CI scope
ruff check .                                               # the whole repository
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

**Public link: https://mullets-luminance-wife.ngrok-free.dev**

Hosted on the team laptop through an ngrok tunnel and available during the evaluation period, not always-on. ngrok shows a one-time warning page; click **Visit Site**.

If the link does not answer, run it locally with the commands in [Quick start (one command)](#quick-start-one-command) (add `-NoTunnel`), or with [Docker Compose](#running-with-docker-compose).

The repository also contains a separate production setup that the public link does not use: a compose override with a TLS proxy ([compose.prod.yml](compose.prod.yml), [deploy/Caddyfile](deploy/Caddyfile)), a deploy workflow ([.github/workflows/deploy.yml](.github/workflows/deploy.yml)), and the steps in the Production section of [docs/runbook.md](docs/runbook.md). Production mode (`ENVIRONMENT=production`) hides the interactive API docs and refuses to start without the required keys.

## Current status (2026-12-05)

Done:

- Requirement derivation (capability extraction, hybrid retrieval, reranker, applicability judge, classifier), developer confirmation, and the verification pipeline with Semgrep rules, evidence validator, decision rules, agent and independent verifier.
- FastAPI service, Celery worker, PostgreSQL with Alembic migrations, Streamlit UI, dashboard, feedback buttons, hardening (limits, redaction, cost caps, production checks).
- The 60-item frozen test set and the measured configurations listed in [docs/results_index.md](docs/results_index.md).
- GitHub client with a comment-only review, and one real review posted on a synthetic pull request by the GitHub App ([docs/github_app_review.md](docs/github_app_review.md)).
- One-command demo scripts ([Quick start](#quick-start-one-command)) and a public link through an ngrok tunnel on the team laptop ([Deployment](#deployment)).
- CI with `test`, `compose` and `audit` jobs.
- Project documents: [docs/architecture.md](docs/architecture.md), [docs/ai_card.md](docs/ai_card.md), [docs/reproducibility.md](docs/reproducibility.md), [docs/data_access.md](docs/data_access.md), [docs/lean_canvas.md](docs/lean_canvas.md), [docs/prd.md](docs/prd.md), and the paper source in [docs/paper/](docs/paper/).

Open:

- Pull request #16 (a Dependabot update of `sentence-transformers` from 5 to 6) is left open on purpose.
- Pull request #18 (a single-container Hugging Face Space image) is left open on purpose.
- The GitHub App review test with the evaluated model `gemini-3.5-flash-lite` (Attempt 3) is not recorded yet; see [docs/github_app_review.md](docs/github_app_review.md).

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
scripts/               Data import, evaluation, environment checks (check_gemini.py, check_env.py), dev.ps1, demo scripts (start_demo.ps1, check_demo.ps1, stop_demo.ps1)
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
