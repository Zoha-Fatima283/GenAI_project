# Product evaluation: latency, cost, API failures, observability

Draft from **existing logs and result files only**; no run was made for this report, and the script `scripts/make_product_eval.py` recomputes every number below (`python -m scripts.make_product_eval`). A number that no file contains is written "not measured". All runs used the **free tier** of the Gemini API with `gemini-3.5-flash-lite` (agent) and `gemini-3.1-flash-lite` (verifier), one run per configuration, on the frozen 60-item test split (labels drafted by an AI assistant and confirmed by exploit tests; no independent human labellers). Single runs: no confidence intervals, and a laptop (Windows, sleeping at times) with a free-tier quota is not a production environment.

## 1. Latency

Unit: **one requirement verification** (`seconds` of a checkpoint row = wall clock around the call, including the waits and retries inside it; the `--pause` between rows is **not** included). Final row per requirement (an API-error row that was resumed is replaced by its re-run).

| configuration | rows | median s | p95 s | max s | mean s | note |
|---|---|---|---|---|---|---|
| S run 1 | 60 | 13.2 | 39.2 | 60 | 16.7 | 49 of 60 rows recovered from a console log, whole seconds |
| S run 2 | 60 | 15.3 | 42.3 | 90 | 18.6 |  |
| B2 | 60 | 1.1 | 1.6 | 2 | 1.2 | one prompt, no tools |
| B3 | 60 | 1.3 | 3.0 | 9 | 1.6 | one prompt, no tools |
| A1 | 60 | 6.7 | 51.6 | 62 | 12.1 |  |
| A2 | 60 | 3.4 | 6.2 | 8 | 3.9 |  |
| A3 | 60 | 14.5 | 34.9 | 58 | 16.3 |  |
| B1 (Semgrep only) | 52 | 0.0 | 0.0 | 0 | 0.0 | no model call; Semgrep time is rounded to 0 in the checkpoint |

Percentiles are linear interpolation over 60 values, so **p95 is driven by 3 rows** and is only indicative. Not measured: end-to-end latency of a pull-request run in the service (queue wait, derive, user confirmation, verify, post): no completed service run exists in the logs; latency of derivation per description (the derivation run took 48 min for 50 descriptions with a 15 s pause after each live call, so its wall time says nothing about call latency; per-call times were not recorded); latency of the rating or injection calls (not recorded per call).

## 2. Cost

`cost_usd` is **estimated by the code from token counts at list prices** (`securespec/verify/budget.py`, USD 0.30 / 2.50 per million input / output tokens; see `docs/pricing_check.md`). The key was on the free tier, so **nothing was actually billed**; the figures say what the same calls would cost on the paid tier at those prices. Final rows only; the cost of the failed (error) attempts is listed separately.

| configuration | cost of the 60 rows, USD | per requirement, USD | cost of all attempts incl. failed ones, USD | note |
|---|---|---|---|---|
| S run 1 | not measured | not measured | not measured | only 11 of 60 rows carry a cost (49 were recovered from a console log) and they were priced before the price update of 2026-12-01 |
| S run 2 | 0.2925 | 0.0049 | 0.3090 | |
| B2 | not measured | not measured | not measured | these prompts bypass the cost meter (the checkpoint holds 0.0 for every row, which means "not counted", not "free") |
| B3 | not measured | not measured | not measured | these prompts bypass the cost meter (the checkpoint holds 0.0 for every row, which means "not counted", not "free") |
| A1 | 0.1265 | 0.0021 | 0.1265 | |
| A2 | 0.1821 | 0.0030 | 0.1821 | |
| A3 | 0.2814 | 0.0047 | 0.2915 | |
| B1 | 0 | 0 | 0 | no API calls |

Live injection run, attempt 1 (26 cases, 4 of them API errors): 0.1095 USD in total, 0.0042 per case (`docs/results_injection_live.md`). Not measured: cost of derivation (no cost meter on capability extraction and the judge), of the rating calls, and **cost of one pull-request run in the service** (the `runs.cost_usd` and `llm_calls` columns exist, but no completed run is in the logs). Arithmetic only, not a measurement: a run that verifies N requirements at the S run 2 mean costs about N x 0.0049 USD.

## 3. API failure rate

An **API error row** is a requirement whose verification ended with a model-call error (`model_error`, `timeout`, `eval_error`); it is counted as Insufficient Evidence, so it lowers the scores. "Row attempts" = every line in the checkpoint (first attempts and re-runs). The rate is per **row**, not per HTTP call: per-call counts are not recorded, and one row makes several calls.

| configuration | row attempts | error rows | failure rate | error rows left in the final result | what the error was |
|---|---|---|---|---|---|
| S run 1 | 62 | 2 | 0.032 | 0 | type not recorded (flag `agent:model_error`) |
| S run 2 | 68 | 8 | 0.118 | 0 | per the copied log lines: 5 rows with `429` (rows 56-60 of attempt 1; row 56 also had a `504 DEADLINE_EXCEEDED` on the verifier call), 2 rows with `503 UNAVAILABLE` (row 43 of attempt 1, which failed twice, and the re-run of row 42 in attempt 2), 1 row (42, attempt 1) with no error line in the log |
| B2 | 60 | 0 | 0.000 | 0 | - |
| B3 | 60 | 0 | 0.000 | 0 | - |
| A1 | 60 | 0 | 0.000 | 0 | - |
| A2 | 60 | 0 | 0.000 | 0 | - |
| A3 | 69 | 9 | 0.130 | 0 | 9 x `429 RESOURCE_EXHAUSTED` (counted in the copied log lines) |
| all seven LLM configurations | 439 | 19 | 0.043 | 0 | |

Other live calls:

| activity | failed | of | note |
|---|---|---|---|
| derivation judge, attempt 1 | 2 | 150 judge batches (50 descriptions x 3) | both answered in the single retry (attempt 2); capability-extraction failures are not recorded |
| live injection run, attempt 1 | 4 | 26 cases | 3 x 503, 1 x 429 (copied log lines) |
| live injection run, attempt 2 (retry of those 4) | 4 | 4 | 429 (daily quota of the agent model) |
| AI rating e2, attempt 1 (`gemini-3.6-flash`) | 18 | 40 calls | 429, free-tier limit 20 requests per day for that model |
| AI rating e2, attempt 2 (`gemini-3.1-flash-lite`) | 0 | 45 calls | |

Cause, as the API reported it (full message in `docs/human_rating/attempt1_gemini-3.5-flash/raw_e2/*.error2.txt` and in the report of the day): the free tier allows **500 requests per day per model for `gemini-3.5-flash-lite`** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`); that quota was exhausted on 2026-12-04, after which every call to the model returned 429. 503 `UNAVAILABLE` is a temporary overload on the provider's side. The copied log lines are in `docs/results_product_eval_api_error_lines.txt`.

What this means for the product: on a free-tier key the tool cannot finish a benchmark-size job reliably (S run 2 needed an attempt, a stop after 5 consecutive errors, a key change and a resume). The code reports the failure and abstains (Insufficient Evidence) instead of guessing, which is the intended behaviour, but the **availability of a deployed service would be bounded by the quota of its key**. Not measured: failure rate on a paid tier, and failure rate per call.

## 4. Observability (what exists in the code; not a measurement)

| what | where | state |
|---|---|---|
| liveness and readiness | `GET /health`, `GET /ready` (database check; the error text is not returned) in `securespec/service/api.py` | implemented |
| structured logs | `JsonFormatter` with a request id, secret redaction filter, upstream request URLs silenced (`securespec/service/hardening.py`) | implemented; no log shipping or retention set up |
| per-run event trail | table `run_events` (`derive_started/finished`, `verify_started/finished`, `failed`, post outcome) via `db.add_event` in `securespec/service/jobs.py` | implemented |
| per-run cost and call count | columns `runs.cost_usd`, `runs.llm_calls` (migration 0002), set from the run budget | implemented; no value from a completed run is in the logs |
| per-requirement decision trace | `flags` on every result row (`decided:v1`, `prompt:...`, `model:...`, the rule that rejected or downgraded a claim) | implemented; used in `docs/error_analysis_test_s_run1.md` |
| alerts | e-mail for High/Critical violations (`securespec/service/alerts.py`) | off unless `ALERT_EMAIL_TO` and `SMTP_HOST` are set; never tested against a real mailbox in these logs |
| metrics endpoint, tracing, dashboards, uptime monitoring | none found in the code | **not implemented** |

## 5. Not measured (summary)

End-to-end pull-request latency; cost per service run; per-call latency and failure rate; derivation latency and cost; behaviour under concurrent users; paid-tier failure rate; deployed-service uptime (the Hugging Face Space has not been built or run); variance between repeated runs (one run per configuration).
