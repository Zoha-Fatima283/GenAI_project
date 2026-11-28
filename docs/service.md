# Service and job flow (F1, confirm step of F3, job flow for F4)

Package `securespec/service/`. Tests: `tests/test_service.py`, `tests/test_service_worker.py`.

## Run it (laptop)
```bash
cp .env.example .env            # GEMINI_API_KEY, GITHUB_TOKEN; optionally SERVICE_API_KEY
docker compose up --build       # db, redis, api (127.0.0.1:8000), worker   (Docker files are NOT tested yet, see below)
# OpenAPI docs: http://127.0.0.1:8000/docs
```
Without Docker: `uvicorn securespec.service.main:app` and `celery -A securespec.service.worker worker -l INFO` (needs Postgres + Redis).

## Flow
```
POST /runs            -> 202 {id}          validates input, stores the run, queues derivation
  (worker) derive     -> status awaiting_confirmation
POST /runs/{id}/edit  {action: promote|demote|remove, asvs_id}      optional, logged
POST /runs/{id}/confirm {asvs_ids?}        confirms (default: all Mandatory) and queues verification
  (worker) verify     -> status done       one result per confirmed requirement
GET  /runs/{id}  /runs/{id}/events         DELETE /runs/{id}     GET /health (no key)
```
Statuses: `queued` -> `deriving` -> `awaiting_confirmation` -> `verifying` -> `done` | `failed`. Edits and confirm are
only allowed in `awaiting_confirmation` (409 otherwise). Send `X-API-Key` when `SERVICE_API_KEY` is set.

Input rules (422 with a clear message): exactly one of `code` / `pr_url`; code <= 200 lines and 80 KB and valid Python;
`pr_url` must be `https://github.com/<owner>/<repo>/pull/<n>`; description 10-5000 chars; level 1-3; <= 10 assumptions.

## Safety rules enforced in `jobs.py`
- A verifier that is missing, crashes, times out, returns garbage or answers for another requirement gives
  **Insufficient Evidence** with a flag (`verifier_unavailable`, `verifier_error`, `timeout`, `verifier_invalid_result`,
  `wrong_requirement_id`). Satisfied/Violated without evidence is downgraded (`VerificationResult.downgraded_if_unsupported`).
- The verifier is loaded from `VERIFIER` (default `securespec.verify:verify_requirement`). If it cannot be imported,
  the run still completes with Insufficient Evidence and a warning on the run.
- Requirements run in parallel, at most `VERIFY_WORKERS` (3) at a time, each with its OWN agent read budget
  (`RepoContext.fork()`); all reads are in one shared `context.searched` record. Deadline `RUN_TIMEOUT_S`.
- Jobs are idempotent (status compare-and-set), so a task delivered twice runs once. Verified with two simultaneous confirms.
- Errors shown to users are fixed text; unknown exceptions show "internal error; see the server log".
- Privacy: pasted code is deleted when the run ends (success or failure). The SHA-256 hash, findings and the context record
  (locations, no source) stay. `DELETE /runs/{id}` removes everything.

## Contract for ZF
`verify_requirement(req: DerivedRequirement, ctx: RepoContext) -> VerificationResult`, called once per confirmed
requirement, in a worker thread. `ctx` is already a per-requirement fork. For snippet runs the file is `snippet.py`.

## What was checked, and how
- 212 tests pass on Python 3.12 and 3.14 (`pytest`). The service tests also pass against real PostgreSQL 16:
  `TEST_DATABASE_URL=postgresql+psycopg://secure:secure@localhost:5432/secure_test pytest tests/test_service.py`
  (this also enables the simultaneous-confirm test).
- A live run was done: uvicorn + a real Celery worker + Redis + PostgreSQL, over HTTP, with only derive and the
  verifier faked. Redis stopped while the API was up: 503 in under a second, run marked failed, API stayed healthy.
- NOT checked: the Dockerfile and docker-compose.yml (no Docker in the sandbox); real derivation (needs the ASVS data and
  an API key); ZF's verifier; a real GitHub PR over the network.

## Changes the team must make 
- README: add `securespec/service/`, `securespec/github_client/`,
  `securespec/context/` to the layout. The Python version in the README, proposal and CI waits for ZF.
- Note: FastAPI 0.115 prints deprecation warnings on Python 3.14 (`asyncio.iscoroutinefunction`, removal in 3.16). Harmless now;
  bump FastAPI during hardening.

## Not built yet
Report formatting (F5), posting the review to the PR (the client is ready; the report is not), the webhook endpoint,
dashboard and feedback (F7), alembic migrations (tables are created at startup), the daily spend cap (needs cost tracking
from the LLM calls), run listing, and splitting the image so the API does not carry torch and Semgrep.
