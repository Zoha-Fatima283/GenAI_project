# Checklist: the real GitHub App COMMENT review on PR #1 (prepared, NOT run)

Target: pull request #1 of `Zoha-Fatima283/shipit-test` (the only repository in `GITHUB_ALLOWED_REPOS`). Goal: exactly **one** review with event `COMMENT` posted by the GitHub App after a real run. If anything fails, record the failure plainly; do not retry silently and do not count a failed or Insufficient-only run as a success.

Status of this machine when the checklist was written (2026-12-04, names only, no values): API healthy on `127.0.0.1:8000`; Docker `db` (Postgres) and `redis` containers up; ngrok forwarding `https://mullets-luminance-wife.ngrok-free.dev` to `http://localhost:8000`; run `23d2c1c8` for PR #1 is in status `queued` (created by the webhook, no worker has taken it); `.env` has `GEMINI_API_KEY`, `SERVICE_API_KEY`, `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY_PATH` (file exists), `GITHUB_INSTALLATION_ID`, `GITHUB_WEBHOOK_SECRET` set; `GITHUB_TOKEN` empty (so the App is used, not a personal token); `GITHUB_ALLOWED_REPOS=Zoha-Fatima283/shipit-test`.

## 0. Before starting

1. **Gemini quota.** The agent model `gemini-3.5-flash-lite` was out of its free-tier daily quota (500 requests per day) on 2026-12-04 with about 20 h to reset. Run `python -m scripts.check_gemini` (5 tiny calls) and only continue if both `LLM_MODEL` and `VERIFIER_MODEL` answer. If it still says 429, **stop**: a run now would produce Insufficient Evidence rows caused by the quota, not by the code.
2. Do not start S v2 or any evaluation queue at the same time (shared quota).
3. `GET http://127.0.0.1:8000/health` returns `{"status":"ok"}`; `docker ps` shows `db` and `redis` healthy.
4. Open `http://127.0.0.1:4040` (ngrok panel) and confirm the public URL below is still the live one. A free ngrok URL changes when ngrok restarts; if it changed, update the App's webhook URL (section 3).
5. Decide the decision version and write it down before the run: `INERT_EVIDENCE_CHECK=false` (decision v1, as in S run 2) or `true` (v2, not yet evaluated live). The worker reads it from `.env`.

## 1. Start the worker (from the project root, venv active; `.env` is read from the working directory)

```powershell
cd C:\Users\Hp\Desktop\GenAI_project
.\.venv\Scripts\Activate.ps1
python -m celery -A securespec.service.worker worker --loglevel=INFO --concurrency=1 --pool=solo
```

- `--pool=solo` because Celery's default process pool does not work on Windows. **This exact command has not been run on this machine yet**: if it fails, record the error and use the alternative below.
- Alternative: `docker compose up worker`. The compose worker uses the same `celery ... --concurrency=2` command, but inside the container `GITHUB_PRIVATE_KEY_PATH` (a Windows path) does not exist, so App authentication would fail unless the key file is mounted; for that reason the local worker is preferred.
- Expected log lines: the worker connects to `redis://localhost:6379`, lists the tasks `securespec.derive_run` and `securespec.verify_run`, then picks up run `23d2c1c8` if its message is still in Redis. If it does **not** pick it up, do **not** redeliver the webhook blindly (that creates a second run for the same PR, and then two reviews are possible): either re-open/re-trigger once and record that there are two runs, or create the run through the API and record that too.

## 2. Environment variables the worker and API need (names; values stay in `.env`)

| variable | needed for | state now |
|---|---|---|
| `GEMINI_API_KEY` | agent, verifier, derivation | set |
| `LLM_MODEL`, `VERIFY_MODEL` = `gemini-3.5-flash-lite`; `VERIFIER_MODEL` = `gemini-3.1-flash-lite` | models used (record them) | set |
| `DATABASE_URL` (`postgresql+psycopg://...`), `REDIS_URL` | run storage and the job queue | set |
| `SERVICE_API_KEY` | UI and scripts calling the API (`X-API-Key`) | set |
| `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY_PATH`, `GITHUB_INSTALLATION_ID` | the worker authenticates as the App (installation token); without the installation id it falls back to `GITHUB_TOKEN` | set (key file exists) |
| `GITHUB_WEBHOOK_SECRET` | the API checks `X-Hub-Signature-256` | set; must equal the secret in the App settings |
| `GITHUB_ALLOWED_REPOS` | only these repositories create runs | `Zoha-Fatima283/shipit-test` |
| `GITHUB_TOKEN` | personal-token fallback | must stay **empty** so the review is clearly posted by the App |
| `INERT_EVIDENCE_CHECK`, `RUN_COST_CAP_USD`, `DAILY_COST_CAP_USD`, `RUN_TIMEOUT_S` | decision version and limits | check before the run |
| `SHIPIT_API_URL` (UI only, default `http://127.0.0.1:8000`) | where the Streamlit UI finds the API | default is fine |

## 3. Webhook (GitHub App settings)

- **Webhook URL:** `https://mullets-luminance-wife.ngrok-free.dev/webhooks/github` (the route is `POST /webhooks/github`; ngrok forwards to `localhost:8000`).
- Content type `application/json`; the secret equals `GITHUB_WEBHOOK_SECRET`; subscribed event: **Pull request**. The API creates a run only for the actions `opened`, `reopened`, `ready_for_review`, only for allowed repositories, and answers `202`; any other event or action is answered `200 ignored`.
- App permissions needed: Pull requests read and write (to post the review), Contents read (to read the changed files). The review is `COMMENT` only: the client cannot send approve or request-changes.
- Delivery evidence: GitHub App, Advanced, Recent deliveries (response code and time), or the ngrok panel at `http://127.0.0.1:4040`.

## 4. Run it

1. Watch the run: `GET /runs/23d2c1c8-...` and `GET /runs/{id}/events` (header `X-API-Key`) go `created`, `derive_started`, `derive_finished`, status `awaiting_confirmation`.
2. **Confirm the requirements** (nothing is verified until a person confirms): in the Streamlit UI (`streamlit run securespec/ui/app.py`) open the run and confirm, or `POST /runs/{id}/confirm`. Record which requirements were confirmed.
3. Wait for `verify_started`, `verify_finished`, status `done`; the worker then posts the review once (`review_url` is the marker that prevents a second post).
4. Check on GitHub: PR #1, Reviews. Expect **one** review by the App, state "Commented", body and inline comments sanitised (no source code beyond quoted evidence lines, max 30 comments). Cross-check with `gh api repos/Zoha-Fatima283/shipit-test/pulls/1/reviews` (count, `user`, `state`). Anything else (zero reviews, two reviews, a state other than COMMENTED) is a **failure to record**.
5. Do not merge or close PR #1 afterwards without recording the final state.

## 5. What to record in `docs/` (new file `docs/github_app_review.md`, then one row in `docs/results_index.md`, and the status lines in `README.md` and `docs/ai_card.md`)

- Date and time, the commit hash of the code that ran, models and decision version, `INERT_EVIDENCE_CHECK` value.
- Quota check output before the run (pass/fail per model; no key).
- Webhook delivery: id, response code (expect 202), time. Run id(s); whether `23d2c1c8` was used or a new run was created and why.
- Event timeline with timestamps from `/runs/{id}/events` (created, derive, confirmed, verify, review posted) and the wall time of each step.
- Requirements listed, requirements confirmed, verdict per requirement, `cost_usd` and `llm_calls` of the run, number of API error rows and their type (429, 503).
- The review: URL, state, number of reviews on the PR, number of inline comments, whether the text matched the stored report.
- Every failure and surprise, stated plainly (worker start problems, 401/403 from GitHub, duplicate runs, stale head SHA, quota errors); an Insufficient-only review caused by API errors is recorded as such and is not evidence that the verification works.
- Honest framing: one run on one small test repository; the test items and labels used elsewhere in this project were AI-drafted and exploit-test-confirmed, so this run demonstrates the integration, not the accuracy.
