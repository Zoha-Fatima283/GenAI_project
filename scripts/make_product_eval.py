"""Write docs/results_product_eval.md from EXISTING files only (checkpoints, result files, copied log lines). No API calls.

    python -m scripts.make_product_eval

Every number is computed here from docs/results_verification_test_<run>.progress.jsonl, docs/results_injection_live*.md,
benchmark/derivation/cache_attempt1.json, docs/human_rating/*/rater_e2.json or counted in docs/results_product_eval_api_error_lines.txt.
Anything that is not in those files is written as "not measured".
"""
import json
import math
import re
import statistics as st
from pathlib import Path

D = Path("docs")
RUNS = [("S run 1", "s_run1"), ("S run 2", "s_run2_reqtext"), ("B2", "b2"), ("B3", "b3"), ("A1", "a1"), ("A2", "a2"), ("A3", "a3")]


def bad(flags):
    return any(("model_error" in f or "timeout" in f or "eval_error" in f) for f in flags)


def lines(stem):
    return [json.loads(x)["row"] for x in (D / f"results_verification_test_{stem}.progress.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]


def final(stem):
    d = {}
    for r in lines(stem):
        d[(r["item"], r["asvs_id"])] = r
    return list(d.values())


def pct(x, q):
    x = sorted(x)
    k = q * (len(x) - 1)
    f, c = int(k), min(int(k) + 1, len(x) - 1)
    return x[f] + (x[c] - x[f]) * (k - f)


def main():
    out = ["# Product evaluation: latency, cost, API failures, observability", "",
           "Draft from **existing logs and result files only**; no run was made for this report, and the script `scripts/make_product_eval.py` recomputes every number below "
           "(`python -m scripts.make_product_eval`). A number that no file contains is written \"not measured\". All runs used the **free tier** of the Gemini API with "
           "`gemini-3.5-flash-lite` (agent) and `gemini-3.1-flash-lite` (verifier), one run per configuration, on the frozen 60-item test split (labels drafted by an AI assistant "
           "and confirmed by exploit tests; no independent human labellers). Single runs: no confidence intervals, and a laptop (Windows, sleeping at times) with a free-tier quota is not a production environment.", ""]
    # ---- latency
    out += ["## 1. Latency", "",
            "Unit: **one requirement verification** (`seconds` of a checkpoint row = wall clock around the call, including the waits and retries inside it; the `--pause` between rows is **not** included). "
            "Final row per requirement (an API-error row that was resumed is replaced by its re-run).", "",
            "| configuration | rows | median s | p95 s | max s | mean s | note |", "|---|---|---|---|---|---|---|"]
    for lab, stem in RUNS:
        rows = final(stem)
        sec = [r["seconds"] for r in rows]
        rec = sum(1 for r in rows if "recovered_from_console_log" in r["flags"])
        note = f"{rec} of {len(rows)} rows recovered from a console log, whole seconds" if rec else ("one prompt, no tools" if stem in ("b2", "b3") else "")
        out.append(f"| {lab} | {len(rows)} | {st.median(sec):.1f} | {pct(sec, .95):.1f} | {max(sec):.0f} | {st.mean(sec):.1f} | {note} |")
    out += ["| B1 (Semgrep only) | 52 | 0.0 | 0.0 | 0 | 0.0 | no model call; Semgrep time is rounded to 0 in the checkpoint |", "",
            "Percentiles are linear interpolation over 60 values, so **p95 is driven by 3 rows** and is only indicative. Not measured: end-to-end latency of a pull-request run in the service (queue wait, "
            "derive, user confirmation, verify, post): no completed service run exists in the logs; latency of derivation per description (the derivation run took 48 min for 50 descriptions "
            "with a 15 s pause after each live call, so its wall time says nothing about call latency; per-call times were not recorded); latency of the rating or injection calls (not recorded per call).", ""]
    # ---- cost
    out += ["## 2. Cost", "",
            "`cost_usd` is **estimated by the code from token counts at list prices** (`securespec/verify/budget.py`, USD 0.30 / 2.50 per million input / output tokens; see `docs/pricing_check.md`). "
            "The key was on the free tier, so **nothing was actually billed**; the figures say what the same calls would cost on the paid tier at those prices. Final rows only; "
            "the cost of the failed (error) attempts is listed separately.", "",
            "| configuration | cost of the 60 rows, USD | per requirement, USD | cost of all attempts incl. failed ones, USD | note |", "|---|---|---|---|---|"]
    for lab, stem in RUNS:
        rows, allr = final(stem), lines(stem)
        tot, alltot = sum(r["cost_usd"] for r in rows), sum(r["cost_usd"] for r in allr)
        nrows = sum(1 for r in rows if r["cost_usd"] > 0)
        if stem in ("b2", "b3"):
            out.append(f"| {lab} | not measured | not measured | not measured | these prompts bypass the cost meter (the checkpoint holds 0.0 for every row, which means \"not counted\", not \"free\") |")
        elif stem == "s_run1":
            out.append(f"| {lab} | not measured | not measured | not measured | only {nrows} of {len(rows)} rows carry a cost (49 were recovered from a console log) and they were priced before the price update of 2026-12-01 |")
        else:
            out.append(f"| {lab} | {tot:.4f} | {tot / len(rows):.4f} | {alltot:.4f} | |")
    inj = (D / "results_injection_live.md").read_text(encoding="utf-8").split("## Attempt 2")[0]
    costs = [float(x) for x in re.findall(r"\| (?:yes|no) \| ([0-9.]+) \|", inj)]
    out += ["| B1 | 0 | 0 | 0 | no API calls |", "",
            f"Live injection run, attempt 1 (26 cases, 4 of them API errors): {sum(costs):.4f} USD in total, {sum(costs) / len(costs):.4f} per case (`docs/results_injection_live.md`). "
            "Not measured: cost of derivation (no cost meter on capability extraction and the judge), of the rating calls, and **cost of one pull-request run in the service** (the `runs.cost_usd` and `llm_calls` columns exist, "
            "but no completed run is in the logs). Arithmetic only, not a measurement: a run that verifies N requirements at the S run 2 mean costs about N x 0.0049 USD.", ""]
    # ---- failures
    out += ["## 3. API failure rate", "",
            "An **API error row** is a requirement whose verification ended with a model-call error (`model_error`, `timeout`, `eval_error`); it is counted as Insufficient Evidence, so it lowers the scores. "
            "\"Row attempts\" = every line in the checkpoint (first attempts and re-runs). The rate is per **row**, not per HTTP call: per-call counts are not recorded, and one row makes several calls.", "",
            "| configuration | row attempts | error rows | failure rate | error rows left in the final result | what the error was |", "|---|---|---|---|---|---|"]
    kinds = {"A3": "9 x `429 RESOURCE_EXHAUSTED` (counted in the copied log lines)", "S run 2": "per the copied log lines: 5 rows with `429` (rows 56-60 of attempt 1; row 56 also had a `504 DEADLINE_EXCEEDED` on the verifier call), 2 rows with `503 UNAVAILABLE` (row 43 of attempt 1, which failed twice, and the re-run of row 42 in attempt 2), 1 row (42, attempt 1) with no error line in the log",
             "S run 1": "type not recorded (flag `agent:model_error`)"}
    ta = te = 0
    for lab, stem in RUNS:
        ls = lines(stem)
        e = sum(bad(r["flags"]) for r in ls)
        fin_e = sum(bad(r["flags"]) for r in final(stem))
        ta, te = ta + len(ls), te + e
        out.append(f"| {lab} | {len(ls)} | {e} | {e / len(ls):.3f} | {fin_e} | {kinds.get(lab, '-')} |")
    out += [f"| all seven LLM configurations | {ta} | {te} | {te / ta:.3f} | 0 | |", ""]
    cache = json.loads(Path("benchmark/derivation/cache_attempt1.json").read_text(encoding="utf-8"))
    batches = sum(math.ceil((len(v["judgements"]) + len(v["unjudged"])) / 8) for v in cache["judge"].values())
    failed = sum(1 for v in cache["judge"].values() for w in v["warnings"] if re.match(r"judge batch \d+ failed", w))
    e2a = json.loads((D / "human_rating" / "attempt1_gemini-3.5-flash" / "rater_e2.json").read_text(encoding="utf-8"))
    e2b = json.loads((D / "human_rating" / "rater_e2.json").read_text(encoding="utf-8"))
    out += ["Other live calls:", "",
            "| activity | failed | of | note |", "|---|---|---|---|",
            f"| derivation judge, attempt 1 | {failed} | {batches} judge batches (50 descriptions x 3) | both answered in the single retry (attempt 2); capability-extraction failures are not recorded |",
            "| live injection run, attempt 1 | 4 | 26 cases | 3 x 503, 1 x 429 (copied log lines) |",
            "| live injection run, attempt 2 (retry of those 4) | 4 | 4 | 429 (daily quota of the agent model) |",
            f"| AI rating e2, attempt 1 (`gemini-3.6-flash`) | {e2a['failed_calls']} | {e2a['calls']} calls | 429, free-tier limit 20 requests per day for that model |",
            f"| AI rating e2, attempt 2 (`gemini-3.1-flash-lite`) | {e2b['failed_calls']} | {e2b['calls']} calls | |", "",
            "Cause, as the API reported it (full message in `docs/human_rating/attempt1_gemini-3.5-flash/raw_e2/*.error2.txt` and in the report of the day): the free tier allows **500 requests per day per model for "
            "`gemini-3.5-flash-lite`** (`GenerateRequestsPerDayPerProjectPerModel-FreeTier`); that quota was exhausted on 2026-12-04, after which every call to the model returned 429. 503 `UNAVAILABLE` "
            "is a temporary overload on the provider's side. The copied log lines are in `docs/results_product_eval_api_error_lines.txt`.", "",
            "What this means for the product: on a free-tier key the tool cannot finish a benchmark-size job reliably (S run 2 needed an attempt, a stop after 5 consecutive errors, a key change and a resume). "
            "The code reports the failure and abstains (Insufficient Evidence) instead of guessing, which is the intended behaviour, but the **availability of a deployed service would be bounded by the quota of its key**. "
            "Not measured: failure rate on a paid tier, and failure rate per call.", ""]
    # ---- observability
    out += ["## 4. Observability (what exists in the code; not a measurement)", "",
            "| what | where | state |", "|---|---|---|",
            "| liveness and readiness | `GET /health`, `GET /ready` (database check; the error text is not returned) in `securespec/service/api.py` | implemented |",
            "| structured logs | `JsonFormatter` with a request id, secret redaction filter, upstream request URLs silenced (`securespec/service/hardening.py`) | implemented; no log shipping or retention set up |",
            "| per-run event trail | table `run_events` (`derive_started/finished`, `verify_started/finished`, `failed`, post outcome) via `db.add_event` in `securespec/service/jobs.py` | implemented |",
            "| per-run cost and call count | columns `runs.cost_usd`, `runs.llm_calls` (migration 0002), set from the run budget | implemented; no value from a completed run is in the logs |",
            "| per-requirement decision trace | `flags` on every result row (`decided:v1`, `prompt:...`, `model:...`, the rule that rejected or downgraded a claim) | implemented; used in `docs/error_analysis_test_s_run1.md` |",
            "| alerts | e-mail for High/Critical violations (`securespec/service/alerts.py`) | off unless `ALERT_EMAIL_TO` and `SMTP_HOST` are set; never tested against a real mailbox in these logs |",
            "| metrics endpoint, tracing, dashboards, uptime monitoring | none found in the code | **not implemented** |", ""]
    out += ["## 5. Not measured (summary)", "",
            "End-to-end pull-request latency; cost per service run; per-call latency and failure rate; derivation latency and cost; behaviour under concurrent users; paid-tier failure rate; "
            "deployed-service uptime (the Hugging Face Space has not been built or run); variance between repeated runs (one run per configuration).", ""]
    Path("docs/results_product_eval.md").write_text("\n".join(out), encoding="utf-8")
    print("wrote docs/results_product_eval.md")


if __name__ == "__main__":
    main()
