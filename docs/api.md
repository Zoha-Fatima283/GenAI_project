# API reference: Ship It? service

Base URL: `http://127.0.0.1:8000` on a laptop, or the public link given in the README. Interactive documentation generated from the code: `/docs` (Swagger UI) and `/openapi.json`. This file was written from the OpenAPI document that the application produces (`GET /openapi.json`) and from `docs/service.md`; the schema test is `tests/test_openapi.py`.

## Authentication and limits
- If the server has `SERVICE_API_KEY` set, send it as the header `X-API-Key` on every endpoint except `/health`, `/ready`, `/stats` and `/webhooks/github`. A wrong or missing key gives 401.
- Request bodies are size-limited (413) and calls are rate-limited per key (429). In production the service refuses to start without its keys.
- Every response carries a request id; log lines are redacted.

## Statuses of a run
`queued` -> `deriving` -> `awaiting_confirmation` -> `verifying` -> `done` or `failed`.
Editing and confirming are accepted only in `awaiting_confirmation` (otherwise 409).

## Endpoints

| Method and path | Purpose | Success | Errors |
|---|---|---|---|
| `POST /runs` | Create a run from a feature description and either pasted `code` or a `pr_url`. For a `pr_url` it first reads the pull request from GitHub once (no model call) and refuses a missing pull request or a repository that is not in `GITHUB_ALLOWED_REPOS` (when that list is set). Stores the run and queues derivation | 202 with the run id | 401, 413, 422 (input rules; pull request not found; repository not enabled), 429, 503 (queue unavailable; GitHub did not answer) |
| `GET /runs` | List runs (query `limit`) | 200 | 401, 422, 429 |
| `GET /runs/{run_id}` | One run: status, mode, description, counts, requirements, results | 200 | 401, 404, 422, 429 |
| `DELETE /runs/{run_id}` | Delete a run and its findings | 204 | 401, 404, 409 (run still being processed), 422, 429 |
| `POST /runs/{run_id}/edit` | Change the proposed list: `action` is `promote`, `demote` or `remove`, with an `asvs_id`. Logged | 200 | 401, 404, 409, 422, 429 |
| `POST /runs/{run_id}/confirm` | Confirm requirements (body `asvs_ids`, default all Mandatory) and queue verification | 202 | 401, 404, 409, 422, 429, 503 |
| `GET /runs/{run_id}/report` | The report; query `format` is `json` (default) or `markdown` | 200 | 401, 404, 409 (not finished), 422, 429 |
| `POST /runs/{run_id}/feedback` | Feedback on a finding: `asvs_id`, `label` (`useful`, `wrong`, `unclear`), optional `comment` | 204 | 401, 404, 409, 422, 429 |
| `GET /runs/{run_id}/events` | Audit events of the run | 200 | 401, 404, 422, 429 |
| `GET /stats` | Aggregate counts for the dashboard | 200 | none |
| `GET /health` | Liveness | 200 | none |
| `GET /ready` | Readiness; also proves the database answers. The database error is never returned | 200 | none |
| `POST /webhooks/github` | GitHub App webhook; requires `x-hub-signature-256` and `x-github-event` | 202 | 422 (bad signature or headers) |

## Request bodies

`POST /runs` (`CreateRunRequest`):

| Field | Type | Rules |
|---|---|---|
| `feature_description` | string, required | 10 to 5000 characters |
| `code` | string or null | valid Python, up to 200 lines and 80 KB; exactly one of `code` or `pr_url` |
| `pr_url` | string or null | `https://github.com/<owner>/<repo>/pull/<n>` |
| `target_level` | integer | 1 to 3 |
| `assumptions` | array of strings | at most 10 |
| `post_review` | boolean | for a pull request: post the COMMENT review when done |

`POST /runs/{run_id}/confirm`: `{"asvs_ids": ["..."]}` (optional list).
`POST /runs/{run_id}/edit`: `{"action": "promote|demote|remove", "asvs_id": "..."}`.
`POST /runs/{run_id}/feedback`: `{"asvs_id": "...", "label": "useful|wrong|unclear", "comment": "..."}`.

## Verdicts in a report
Each finding has one verdict: `Satisfied`, `Violated` or `Insufficient Evidence`, with evidence spans (file, lines, quoted code), an explanation, flags (for example `no_logic_in_span`, `verifier_unavailable`, `timeout`) and a list of what was not read. `Insufficient Evidence` is never a pass.

## Example (curl, local)
```bash
curl -s -X POST http://127.0.0.1:8000/runs \
  -H "Content-Type: application/json" -H "X-API-Key: $SERVICE_API_KEY" \
  -d '{"feature_description":"Users can view their own orders by id","code":"<python source>","target_level":1}'
# -> {"id": "<run id>", ...}   poll: GET /runs/<run id> until status is awaiting_confirmation
curl -s -X POST http://127.0.0.1:8000/runs/<run id>/confirm -H "X-API-Key: $SERVICE_API_KEY" -H "Content-Type: application/json" -d '{}'
curl -s "http://127.0.0.1:8000/runs/<run id>/report?format=markdown" -H "X-API-Key: $SERVICE_API_KEY"
```
Replace `<python source>` with the JSON-escaped code and omit the header when no key is set. The `confirm` call with `{}` confirms all Mandatory requirements.
