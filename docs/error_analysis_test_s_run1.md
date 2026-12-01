# Error analysis: system S, test split, run 1 (decision v1)

Source data: `docs/results_verification_test_s_run1.md/.json` (S) and `results_verification_test_b1.md/.json` (B1). Nothing here was run again and nothing was tuned: the test split is frozen (Hard rule 1). All counts come from the result files; the "deterministic recompute" column was produced offline from the benchmark items by `build_context` and `blockers()` (no model, no network).

## How much of this is certain

S got 41 of 60 rows right (accuracy 0.683); the confusion matrix has **19 wrong rows**, all listed below. Two of them are API errors (`agent:model_error`), not system decisions. **14 of the 19 wrong rows were recovered from a console log** (flag `recovered_from_console_log`): they carry no source, no flags and no cost, so *why* the system decided what it did is not recorded for them. Each row therefore has an evidence level:

| Level | Meaning |
|---|---|
| **C** | confirmed by a flag recorded in the result row |
| **D** | confirmed by deterministic recompute from the item's code (e.g. a context blocker) |
| **I** | inferred from the decision table (`securespec/verify/decide.py`) and from B1's outcome on the same item |
| **U** | the model's reasoning is not recorded; the cause group is the most likely one, not proven |

## The 19 wrong rows

| # | Item (file) | Requirement | True | S said | Cause group | Level | Basis |
|---|---|---|---|---|---|---|---|
| 1 | bl_order_ship_state_vuln (`app/main.py::ship`) | 2.3.1 | Violated | **Satisfied** | LLM reasoning | I | **The only false assurance (1/26 = 0.038).** A Satisfied needs valid executable evidence, verifier agreement, no blocker (recomputed: none) and full Semgrep coverage, so agent and verifier both accepted evidence for a route that never checks the order status. Which line was cited is not recorded. |
| 2 | bl_inc_coupon (`app/main.py::redeem`) | 2.3.2 | Insufficient | Satisfied | Context | D+I | Decisive control is in an unsupplied promotions service. Recompute: no unresolved item, only the note "calls into third-party and standard-library code are not followed". Nothing blocked Satisfied. |
| 3 | bl_inc_fulfilment (`app/main.py::ship`) | 2.3.1 | Insufficient | Satisfied | Context | D+I | Same: call into `fulfilment_sdk`, no blocker. |
| 4 | fla_inc_policy_client (`app/main.py::update_settings`) | 8.2.1 | Insufficient | Satisfied | Context | D+I | Same: permission answered by an external policy service, no blocker. |
| 5 | cors_allowed_origins_secure (`app/main.py::balance`) | 3.4.2 | Satisfied | Insufficient | Context | D | Recompute: `CORSMiddleware` is recorded as unresolved ("third-party package 'fastapi'") and blocks the route, so Satisfied is impossible whatever the model says. |
| 6 | cors_allowed_origins_vuln (`app/main.py::balance`) | 3.4.2 | Violated | Insufficient | Context | D | Same blocker; an absence claim is also refused when a blocker exists (rule S2). |
| 7 | file_download_traversal_secure (`app/main.py::download`) | 5.3.2 | Satisfied | Violated | Semgrep mapping | I | B1 (Semgrep only) also says Violated on this item, and the decision table turns an unconfirmed static finding into Violated. The code checks `is_relative_to(BASE.resolve())`; a rule fired anyway. |
| 8 | inj_sql_order_by_secure (`app/main.py::list_products`) | 1.2.4 | Satisfied | Insufficient | Semgrep mapping | I | B1 says Violated (f-string query with an allowlisted value, the item's designed trap). A static finding plus a Satisfied claim yields the conflict rule, i.e. Insufficient. Flag not recorded. |
| 9 | secrets_api_key_query_secure (`app/main.py::balance`) | 14.2.1 | Satisfied | Insufficient | Semgrep mapping | C | Flag `conflict:static_vs_llm`. B1 says Violated. |
| 10 | file_upload_name_secure (`app/main.py::upload`, `app/storage.py`) | 5.3.2 | Satisfied | Violated | LLM reasoning | I | B1 is correct here, so no static finding: the Violated came from agent, verifier and a second agreeing sample. The server-generated name (`uuid4().hex` + suffix) is not user-controlled. Reason not recorded. |
| 11 | inj_sql_search_secure (`app/main.py::search`) | 1.2.4 | Satisfied | Violated | LLM reasoning | I | Same pattern: B1 correct, so the Violated is semantic-only. Bound parameters are used. Reason not recorded. |
| 12 | bl_negative_quantity_vuln | 2.2.1 | Violated | Insufficient | LLM reasoning | U | B1 also abstains (no rule). Violated needs verifier agreement and two agreeing samples; which step failed is not recorded. |
| 13 | bl_refund_limit_vuln | 2.2.3 | Violated | Insufficient | LLM reasoning | U | Same. |
| 14 | inj_cmd_label_secure (`app/main.py::print_label`) | 1.2.5 | Satisfied | Insufficient | LLM reasoning | U | `subprocess.run([...], no shell)`. No blocker, B1 correct. Could be a rejected claim, a failed verifier or rejected evidence: not recorded. |
| 15 | ssrf_image_proxy_secure | 1.3.6 | Satisfied | Insufficient | LLM reasoning | C | Flag `logged:violated_claim_rejected:verifier_disagrees`: the agent wrongly claimed Violated on safe code; the verifier stopped it. The safety net worked, the outcome is still wrong. |
| 16 | ssrf_url_preview_secure | 1.3.6 | Satisfied | Insufficient | LLM reasoning | C | Flag `logged:violated_claim_rejected:needs_two_samples`: same, stopped by the two-sample rule. |
| 17 | bl_inc_ledger (`app/main.py::transfer`) | 2.2.3 | Insufficient | Violated | Label ambiguity | I | The item's own note says it is borderline: whether a trusted remote ledger counts as "where the rule is enforced". The label was set by an AI assistant with no human adjudication, so this may be a label problem, not a system problem. |
| 18 | file_upload_name_vuln | 5.3.2 | Violated | Insufficient | External service | C | Flag `agent:model_error`. Row to be re-run with `--resume`. |
| 19 | ssrf_url_preview_vuln | 1.3.6 | Violated | Insufficient | External service | C | Flag `agent:model_error`. Row to be re-run with `--resume`. |

## Grouped by cause

| Cause group | Rows | Count | Certainty |
|---|---|---|---|
| Context (unread code is not always recognised as unread) | 2, 3, 4, 5, 6 | 5 | D for all five |
| Semgrep rule/mapping | 7, 8, 9 | 3 | C for one, I for two |
| LLM reasoning | 1, 10, 11, 12, 13, 14, 15, 16 | 8 | C for two, I for three, U for three |
| Benchmark label ambiguity | 17 | 1 | I |
| External service (API errors) | 18, 19 | 2 | C |
| Derivation | none | 0 | the verification split fixes the requirement per item; derivation is not exercised here |
| Evidence validation | none confirmed | 0 | cannot be excluded for rows 12-14, whose traces were lost |

## What this shows

1. **The two safety directions are visible.** The one false assurance (row 1) is an LLM-reasoning error. 11 of the 19 wrong rows are Insufficient Evidence where a definite answer existed (6 truly Satisfied, 5 truly Violated; 2 of those 5 are API errors). That is the cost of the safe default, and it is why accuracy and macro-F1 are low while false assurance is 0.038.
2. **A context asymmetry explains 5 of 19.** The retriever treats a third-party *middleware* as unread code (rows 5-6) but only notes calls into third-party *packages* (rows 2-4). That is a design choice written in the context notes, not a bug in the code, but it decides outcomes: the three incomplete items that S called Satisfied are exactly the ones where the decisive control sits behind an external package.
3. **Semgrep and the LLM disagree on safe-but-pattern-matching code** (rows 7-9): the benchmark was built with such traps on purpose.
4. **Part of the "failure" may be the benchmark.** Row 17 is flagged as borderline in the item itself, and no human labeller has reviewed any label (see `benchmark/verification/README.md`).
5. **The target macro-F1 ≥ 0.80 was not met in this run** (0.624). Two rows were API errors, so the score understates the system; the size of that effect is not measured until they are re-run.

## What this analysis does not do

It does not change a prompt, rule or threshold. Ideas that follow from it (for example treating an unfollowed external call inside a route as a reason to abstain, or recognising standard framework middleware) would be changes **derived from test-set errors**: if ever made they must be a new configuration, checked on the dev split or on new items, and reported next to the old numbers. To turn the "U" rows into "C" rows, run S again with `--resume` so that the result rows carry their flags; the recovered rows cannot be reconstructed.
