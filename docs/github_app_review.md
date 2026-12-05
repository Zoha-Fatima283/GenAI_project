# Real GitHub App review on a pull request: integration test log

Status: **Attempt 1 failed first on a GitHub client bug (Part A), then reached verification after the fix (Part B). Attempt 2 (still the override model `gemini-3.1-flash-lite`, not the evaluated configuration) ran end to end on 2026-12-05: derivation, confirmation, verification and one real COMMENT review posted by the GitHub App on PR #2 (1 review, state COMMENTED, 0 inline comments, no duplicate). The review-posting step is therefore tested once, on one synthetic PR. A run with the evaluated model `gemini-3.5-flash-lite` has not been done.**

This is an integration test of the whole path (webhook, queue, worker, GitHub read, verification, review post) on one small
synthetic test repository, `Zoha-Fatima283/shipit-test`. It shows whether the integration works. It is not an accuracy result
and nothing here is an evaluation number. The labelled test items used elsewhere in this project were drafted by an AI
assistant and confirmed by exploit tests; no independent human labelled them.

---

## Attempt 1 (integration test, override model)

Attempt 1 has two parts: **Part A** (before the fix, run `23d2c1c8`, failed) and **Part B** (after the fix, run `96cbcf63`, finished). Part A is below; Part B follows the section "What this attempt shows".

All times are UTC unless stated; the machine clock is PKT (UTC+5).

### Setup
| item | value |
|---|---|
| Code that ran | commit `99a422e` on branch `feature/final-stretch` (main folder, clean tree) |
| Worker command | `python -m celery -A securespec.service.worker worker --loglevel=INFO --concurrency=1 --pool=solo` (the command from `docs/github_app_review_checklist.md`; this was its first run on this machine and it started and connected without error) |
| Models (worker process only, not in `.env`, nothing committed) | `LLM_MODEL=gemini-3.1-flash-lite`, `VERIFY_MODEL=gemini-3.1-flash-lite`; `VERIFIER_MODEL=gemini-3.1-flash-lite` (from `.env`) |
| Override model, why | the evaluated agent model is `gemini-3.5-flash-lite`; this attempt used the lighter model on purpose, so it is **not** the evaluated configuration |
| Other process-only overrides | `DATABASE_URL` and `REDIS_URL` with the host written as `127.0.0.1` instead of `localhost`. After the Docker restart, `localhost` resolves to `::1` first, and that address accepted connections but never answered, so psycopg waited forever. The API (port 8000) was restarted the same way before this test. |
| Decision version | not reached. The effective `INERT_EVIDENCE_CHECK` is `True` (the code default; the value in `.env` is empty), i.e. decision table v2 would have applied |
| GitHub settings | `GITHUB_ALLOWED_REPOS=Zoha-Fatima283/shipit-test`; App id, installation id, private key file and webhook secret set (names only); `GITHUB_TOKEN` empty, so the App would post |
| Worker lifetime | started 20:33:01, stopped 20:35:02 (about 2 minutes) |
| Services | real Postgres and Redis containers (`genai_project-db-1`, `genai_project-redis-1`); local API on 127.0.0.1:8000; ngrok `https://mullets-luminance-wife.ngrok-free.dev` to `localhost:8000`; `/health` through ngrok returned `{"status":"ok"}` (200) |

### Quota check before the run (`scripts.check_gemini`, one tiny request per model)
| model | result |
|---|---|
| gemini-3.1-flash-lite | ok (1.3 s) |
| gemini-3.5-flash-lite | ok (0.6 s) |
| gemini-3.5-flash | ok (26.7 s) |
| gemini-3.7-flash | FAILED: ServerError 504 DEADLINE_EXCEEDED (38.0 s) |
| gemini-3.8-flash | FAILED: ServerError 503 UNAVAILABLE (8.2 s) |

The script ran with the two model overrides above. The 3.5-flash-lite answer is one tiny request, not proof that the daily quota has
reset.

### The pull request
- PR #1, `Zoha-Fatima283/shipit-test`, head `17b3543160`, branch `pr-1` to `main`, open, not a draft, **0 reviews and 0 comments before and after**.
- Title: "Add a profile endpoint that reads the user from a JWT bearer token".
- Description: "Usability/GitHub App test PR (synthetic code, no real data). Adds one FastAPI endpoint in app/main.py."
- Changed file: `app/main.py` (+20 / -0). It reads the bearer token and calls `jwt.decode(token, options={"verify_signature": False})`.
  Whether the verifier flags that is what Attempt 2 should show; nothing was verified in Attempt 1.

### Webhook and run
- Run `23d2c1c8-cec3-4bd3-b006-3b54d99af92e` was created by the real webhook on 2026-12-04 09:21:19 and had waited in the queue since. It was used as it was; **no webhook was redelivered**.
- A second run, `97b2f932-5641-44da-b210-f5c4c3a93d39`, for **PR #2** (`feature/orders-api`, "Add login and order lookup endpoints", file `orders_api.py`), had been created by a webhook (HTTP 202) at 2026-12-04 20:25:40 (a pull request opened in the test repository after the checklist was written). The worker took both queued messages. PR #2 was **derived only** (20 requirements, 11 s, `awaiting_confirmation`); it was not confirmed, not verified, no review. It is still `awaiting_confirmation` in the database.
- The webhook route answers an unsigned request with 401 (two such calls in the ngrok panel were my own checks); one 502 appeared while the API was being restarted.

### Event timeline of run 23d2c1c8
| time (UTC) | event | wall time |
|---|---|---|
| 2026-12-04 09:21:19 | created (webhook) | waited in the queue about 11 h 12 min |
| 20:33:05 | derive_started | |
| 20:33:45 | derive_finished: 20 requirements listed | **40 s** |
| 20:34:16 | confirmed: v5.0.0-9.2.1, v5.0.0-9.1.3, v5.0.0-7.2.1 | 31 s after derive |
| 20:34:16 | verify_started | |
| 20:34:18 | **failed**: "internal error; see the server log" | **2.5 s** |

### Requirements
- Derived: **20** (3 Mandatory, 5 Recommended, 12 Not applicable). Detected capabilities: `authentication`, `session_token_handling`. Level 1. No warnings.
  - Mandatory: `v5.0.0-9.2.1` (expiry/validity of the JWT), `v5.0.0-9.1.3` (validate the token with trusted keys), `v5.0.0-7.2.1` (verify the token to authenticate).
  - Recommended (level 2): `10.3.1`, `10.3.3`, `9.2.2`, `9.2.3`, `9.2.4`.
  - Not applicable: 12 (for example `7.2.4`, `10.2.1`, `10.4.5`, `3.3.4`), each with a one-line reason.
- Confirmed: **the 3 Mandatory ones**. **In pull-request mode nothing is confirmed automatically** (every `confirmed` flag was 0 after derivation; verification only starts after a person confirms). The confirmation was made by me through `POST /runs/23d2c1c8-.../confirm` (HTTP 202), choosing the same selection the Streamlit UI pre-ticks (the Mandatory requirements). It was an operator action, not a system decision, and the 5 Recommended ones were left unconfirmed.

### Verdicts
**None.** The run failed before any verdict. No explanation or flags exist.

### Cost, calls, time
- Derivation: 4 Gemini calls for PR #1 (and 4 for PR #2), all HTTP 200. Verification: 0 calls.
- The run record shows `cost_usd = 0` and `llm_calls = 0` (the counters cover the verification step only). Quota-check requests are separate.
- Wall time: derive 40 s, verify 2.5 s to failure, whole worker session about 2 minutes.

### The failure
- **Stage:** the verify step, before any model call, while reading the pull request from GitHub (`make_context` then `load_pr_task` then `GitHubClient.get_pull_request`, `GET /repos/Zoha-Fatima283/shipit-test/pulls/1`).
- **Exact error:** `httpx.DecodingError: Error -3 while decompressing data: incorrect header check` (raised from `securespec/github_client/client.py` line 161, in `_request`).
- **Cause (read from the code, not changed):** `_request` reads the response body with `iter_bytes()`, which already decompresses it, and then builds a new `httpx.Response` from the same headers (including `Content-Encoding: gzip`) around the decompressed bytes. httpx decompresses a second time and fails. GitHub answers with gzip, so every real GET through this client should fail. The unit tests use mock responses without that header, so they do not show it.
- **Retry:** the same `get_pull_request` call was repeated once on its own (a read-only GET, no run or webhook touched) and failed with the same error, so it is deterministic. A `failed` run cannot be verified again (verification only starts from `awaiting_confirmation`), and redelivering the webhook was not allowed in this attempt, so the run was not retried. No code was changed.
- **Other errors:** none in the worker log besides this traceback (the log also has the usual unauthenticated Hugging Face Hub warning and model-loading progress lines).

### The review
- **Posted: no.** `review_url` is empty; GitHub shows 0 reviews and 0 comments on both PR #1 and PR #2 after the test. There is nothing to say about the review state (COMMENT is the only state the client can send) or its content.

### Left behind
- Run `23d2c1c8` is `failed`; run `97b2f932` (PR #2) is `awaiting_confirmation`; the Redis `celery` queue is empty; the worker is stopped.
- The smoke stack (`shipit_smoke`) was stopped, not removed; its volumes are kept.

### What Part A shows
- Part A works: the webhook creates the run and queues it (202); the local API and the ngrok route work; the worker command works on Windows with `--pool=solo`; derivation of a real PR title and description works with the lighter model (40 s); the confirmation step works.
- Does not work: reading a pull request from GitHub fails on every call because of the gzip bug above, so no pull-request run can reach verification, and the review path was not exercised at all.

### The fix (found by Part A)
- Branch `fix/github-client-gzip`, commit `eb1f1a8` "fix(github): do not decompress GitHub responses twice" (7 lines in `securespec/github_client/client.py`: the rebuilt response no longer carries `Content-Encoding`, `Content-Length` or `Transfer-Encoding`). Pull request #19 into `dev` (open, not merged).
- 8 regression tests with really gzip-compressed bodies through every method that uses `_request`; 6 of them failed with the live error before the fix. Full suite 653 passed, 4 skipped; ruff clean.
- Checked against real GitHub with three read-only calls (pull request, file list, file content) before the worker was restarted.
- **CI on PR #19: `audit` and `compose` pass, `test` fails (90 failures, then pytest crashes with a `RecursionError` while formatting a failure).** This is not caused by the fix: the same suite passes locally on Windows (653 passed) and on Linux in a Python 3.14 container (654 passed). Cause found by reproducing in the container: with `opentelemetry-api` 1.46.0 (released after the last green CI run), the built-in telemetry of `fastapi` 0.165.1 (`fastapi/telemetry/_asgi.py`) calls `_logs.get_logger(...)` with the old signature and raises `TypeError: get_logger() takes 1 positional argument but 3 positional arguments ... were given` on every request. `requirements.txt` pins only `fastapi==0.165.*`, so a fresh install picks up the broken pair. Not fixed yet; waiting for a decision.

---

## Attempt 1, Part B: after the fix (run `96cbcf63`)

### Setup
| item | value |
|---|---|
| Code that ran | the fixed worktree `shipit_fix2`, commit `eb1f1a8`; the worker log prints `WORKER IMPORTS securespec FROM: ...\shipit_fix2\securespec\__init__.py` |
| Worker | same Celery arguments as before (`--concurrency=1 --pool=solo`), started through a three-line launcher that prints the import path first; running 20:42:40 to 20:51:33 UTC (stopped after this run) |
| Models | `LLM_MODEL` and `VERIFY_MODEL` = `gemini-3.1-flash-lite` for the worker process only; `VERIFIER_MODEL` = `gemini-3.1-flash-lite`. Still the override model, not the evaluated one |
| Decision version | `decided:v2` (`INERT_EVIDENCE_CHECK` effective value `True`) |
| Other overrides | `DATABASE_URL` and `REDIS_URL` with host `127.0.0.1` (the `::1` hang described above) |

### Which pull request and how the run was created
- Run `96cbcf63-31d4-4eb8-9c8d-2a73be1cb1c6` analysed **PR #2** (`Zoha-Fatima283/shipit-test`, "Add login and order lookup endpoints", head `c6afaae04e`, file `orders_api.py`, 23 lines), **not PR #1**.
- It was **not** created by a webhook: its first event is `created` with detail "pull request" (webhook runs say "webhook"). It was created from the pull request URL through the API (the UI form or a direct call; the stored record cannot tell which), at 20:46:49 UTC, with `post_review = false`.
- The webhook run for PR #2 (`97b2f932`) is a different run and is still `awaiting_confirmation`. The PR #1 run (`23d2c1c8`) is still `failed`; PR #1 has not been re-run.

### Timeline and cost
| time (UTC) | event | wall time | Gemini calls |
|---|---|---|---|
| 20:46:49 | created, derive started | | |
| 20:47:15 | derive finished: 20 requirements | 26 s | 4 (all 200) |
| 20:47:27 | confirmed `v5.0.0-6.2.1`, `v5.0.0-8.2.2` (by a person, 12 s later; not by me) | | |
| 20:47:27 | verify started | | |
| 20:47:45 | verify finished: both Insufficient Evidence | 18.4 s | 8 (all 200) |

Run record: `llm_calls = 8`, `cost_usd = 0.006253` (verification only). No 429, 503, 504 or timeout lines; no error; no warnings. The verifier read `orders_api.py` from GitHub (changed file, then `get_file` twice; 764 bytes sent each time), so the fixed client works against real GitHub.

### Verdicts, flags, explanations
Both requirements got the same result:

| requirement | verdict | flags | explanation |
|---|---|---|---|
| `v5.0.0-6.2.1` | Insufficient Evidence | `logged:violated_claim_rejected:no_evidence`, `decided:v2`, `prompt:agent-v1/verifier-v1`, `model:gemini-3.1-flash-lite` | "A violation was suggested but could not be validated (no_evidence); a person should check." |
| `v5.0.0-8.2.2` | same | same | same |

No evidence spans, no severity, no CWE, no missing-context entries. Reading: the model claimed a violation but gave no evidence span, and the deterministic evidence check rejected the claim. This is not an API failure, and the stored record cannot show whether the model gave no spans or the spans were dropped earlier. The same flag appeared on 5 of 5 verified requirements in the earlier smoke-test runs (a different stack), so it looks systematic rather than random; it is an observation from a handful of runs, not an evaluation result.

### The review
- **Not posted**, as designed for this run: `post_review = false`, `review_url` empty. GitHub shows 0 reviews and 0 comments on PR #1 and on PR #2.
- So the review-posting step (App authentication, one COMMENT review, review URL and state) is **still untested on GitHub**. It needs a run with `post_review = true`, for example the webhook run `97b2f932` for PR #2 once confirmed, or a new webhook run for PR #1.

### What Part B shows
- Works after the fix: reading a real pull request and its files from GitHub, derivation (26 s), confirmation, verification with real model calls (18 s, 8 calls), no API errors.
- Does not yet work or is not shown: any verdict other than Insufficient Evidence (the claim was rejected for lack of evidence on both requirements), and the review post.
- Left running or open: CI on PR #19 is red because of the `fastapi` / `opentelemetry-api` incompatibility above, which affects every fresh install and every CI run on `dev`.

---

## Attempt 2 (integration test with the override model `gemini-3.1-flash-lite`; review posted)

**This is not the evaluated configuration.** The evaluated agent model is `gemini-3.5-flash-lite`; this run used `gemini-3.1-flash-lite`. It is one integration test on one synthetic pull request. It shows that the path works (create run, derive, confirm, verify, post one review). It is **not an accuracy result**, and nothing here is an evaluation number. The test items and labels used elsewhere in this project were drafted by an AI assistant and confirmed by exploit tests, not by independent humans. A run with the evaluated model is still to do and is not recorded here.

Since Part B: the gzip fix and the `opentelemetry-api<1.46` pin were merged into `dev` (PR #19, CI green), and the UI polish was merged (PR #20).

### Facts (read from the database and from GitHub; times UTC, the machine clock is PKT, UTC+5)
| item | value |
|---|---|
| Run id | `3c5b3962-a823-4e14-8a79-091f702dfdfe`, status `done`, no error, no warnings |
| How it was created | from the pull request URL (first event `created` with detail "pull request", not "webhook"), `post_review = true`. No webhook delivery was involved; the delivery id is **not recorded** (none exists for this run). Whether it came from the UI form or a direct API call is not recorded |
| Pull request | PR #2, `Zoha-Fatima283/shipit-test`, "Add login and order lookup endpoints", head `c6afaae04e0a2c1071a2a344d2b03c867c3db097`, file `orders_api.py`, open, not merged |
| Code that ran | the main project folder on branch `dev`, commit `a440658` (merge of PR #20) when this was recorded; the folder was updated to it before the worker was started (about 10:53 UTC, from the process start time). The worker's own log was not kept, so this is inferred, not read from the worker: **not recorded** as direct evidence |
| Models | verification flags show `model:gemini-3.1-flash-lite` for both findings. The model used for derivation, and the `LLM_MODEL` / `VERIFY_MODEL` / `VERIFIER_MODEL` values of the worker process, are **not recorded** |
| Decision version and prompts | `decided:v2`, `prompt:agent-v1/verifier-v1` |
| Quota check before the run | **not recorded** (`scripts.check_gemini` was not run for this attempt) |
| Who confirmed | a person, through the API or UI (confirmation is never automatic in pull-request mode); which one is **not recorded** |

### Event timeline
| time (UTC) | event | step time |
|---|---|---|
| 2026-12-05 11:06:32 | created (pull request URL) | |
| 11:06:32 | derive_started | |
| 11:06:41 | derive_finished: 20 requirements listed | 8.8 s |
| 11:06:45 | confirmed `v5.0.0-6.2.1`, `v5.0.0-8.2.2` | 4.3 s after derive |
| 11:06:45 | verify_started | |
| 11:07:06 | verify_finished: `6.2.1` Insufficient Evidence, `8.2.2` Violated | 21.0 s |
| 11:07:08 | review_posted | 1.9 s after verify |

Whole run: 34 s from creation to the last update.

### Requirements
- Derived: **20** (2 Mandatory, 3 Recommended, 15 Not applicable). Capabilities: `authentication`, `password_handling`, `object_access_by_id`, `role_permission_checks`. Level 1.
  - Mandatory (and confirmed): `v5.0.0-6.2.1` (password handling for user authentication), `v5.0.0-8.2.2` (users may only access their own order data).
  - Recommended (not confirmed): `v5.0.0-8.3.3`, `v5.0.0-6.3.8`, `v5.0.0-6.3.5`.

### Verdicts, flags, explanations
| requirement | verdict | severity, CWE | flags |
|---|---|---|---|
| `v5.0.0-6.2.1` | Insufficient Evidence | none | `logged:violated_claim_rejected:no_evidence`, `decided:v2`, `prompt:agent-v1/verifier-v1`, `model:gemini-3.1-flash-lite` |
| `v5.0.0-8.2.2` | **Violated** | Critical, CWE-639 | `decided:v2`, `prompt:agent-v1/verifier-v1`, `model:gemini-3.1-flash-lite`; basis `semantic-only` |

- `6.2.1`: "A violation was suggested but could not be validated (no_evidence); a person should check." No evidence span. This is the same pattern as in Part B: a claimed violation without an evidence span is rejected by the deterministic check.
- `8.2.2`: "The `get_order` endpoint takes an `order_id` as input and fetches the corresponding order from the database without verifying if the requesting user (which is not even authenticated or associated with the request context in this endpoint) has authorization to view that specific order. This is a direct instance of IDOR/BOLA." Evidence span: `orders_api.py` lines 16 to 23 (the `@app.get("/orders/{order_id}")` handler and its database query). A suggested fix (unverified) is stored: add authentication and filter the query by the user id. Whether the finding is correct was not judged here; this document records what the system said.
- The basis is `semantic-only`: no rule-based (Semgrep) finding supported it.

### Cost, calls, time
`llm_calls = 10`, `cost_usd = 0.007766` (verification only; derivation calls are **not recorded** in the run record). Wall time per step is in the timeline. API error rows (429, 503): none shown in the run record; the worker log was not kept, so this was not checked there.

### The review on GitHub (read with `gh api`)
- **One review** on PR #2, id `6202594463`, https://github.com/Zoha-Fatima283/shipit-test/pull/2#pullrequestreview-6202594463
- State: **COMMENTED**. Author: `shipit-project-test[bot]` (type Bot, the GitHub App). Submitted 2026-12-05 11:07:07 UTC, on commit `c6afaae04e`, which is the PR head.
- **Inline comments: 0.** Issue comments on the PR: 0. **No duplicate**: `reviews` has exactly one entry, and the run's `review_url` equals it. PR #1 still has 0 reviews.
- Why no inline comments: the worker's review step (`post_review_for` in `securespec/service/jobs.py`) sends only the summary body and passes no inline comments, so 0 is what the code does, not a failure.
- Body (as GitHub shows it): a title "Ship It? security requirement review"; "Violated: 1 | Insufficient Evidence: 1 | Satisfied: 0"; one line for the Violated finding (severity, id, `orders_api.py:16`, the explanation, which GitHub shows cut off with "[truncated]"); one line for the Insufficient Evidence finding; and the footer "Automated review aid, not a penetration test. Posted as a comment only: it cannot approve or block a merge, and it never changes code. Insufficient Evidence means a person must check."
- Whether the review text matches the stored report: the counts, ids, severity and explanation match what is in the run record; the explanation is shortened in the review.

### Failures and surprises
- No run failure and no error in this attempt.
- The review explanation is truncated in the posted text ("[truncated]"), by design of the length limit; the full text is in the report.
- One of two verified requirements came out as Insufficient Evidence because a claimed violation had no evidence span (as in Part B).
- Facts that could not be read afterwards: the worker log and its model settings, the derivation model and call count, the quota check, and who confirmed (see the table above).

### What this attempt shows, and what it does not
- Shows: the whole path works once with real GitHub and the App: PR URL to run, derivation, confirmation, verification with real model calls, and exactly one COMMENT review posted by the App, with the right commit, no duplicate, no inline comments.
- Does not show: accuracy of any verdict; behaviour with the evaluated model `gemini-3.5-flash-lite`; the webhook path to a posted review (this run did not come from a webhook); inline comments (never sent by this code path); more than one pull request.

---

## Attempt 3 (evaluated model `gemini-3.5-flash-lite`)

*Not run yet.* Record, as in the checklist: date and time, commit, models and `INERT_EVIDENCE_CHECK`, quota check output, webhook delivery id and status (or how the run was created), run id, event timeline, requirements derived and confirmed (and by whom), verdict, explanation and flags per requirement, cost and calls, the review URL, state and number of inline comments, and every failure.
