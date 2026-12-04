# Error analysis: system S, test split, run 1 (decision v1)

> **Refreshed:** the sections below this line (up to "What this analysis does not do") are the original S run 1 analysis and are unchanged. Newer runs are analysed in the sections after it: **S run 2, B2, how the runs compare, and API errors**. S run 1 was measured with the requirement text replaced by the bare ASVS id (harness defect, see `docs/results_index.md`); its 19-row table below was written before 2 of its API-error rows were resumed.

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


---

# Refresh: S run 2, B2, comparison, API errors

Sources: `docs/results_verification_test_s_run2_reqtext.md/.json` (+ `.progress.jsonl`, the per-row checkpoint with every flag), `..._b2.*`, `..._s_run1.*`. Nothing was run again, no prompt, rule, threshold or result file was changed, and the test split stays frozen. Evidence levels as above; for S run 2 the per-row flags are recorded (no row was recovered from a console log), so most rows are level C. Test items and labels were drafted by an AI assistant and confirmed by exploit tests; no independent human labeller.

## S run 2 (decision v1, real requirement wording, `gemini-3.5-flash-lite` / `gemini-3.1-flash-lite`): 14 wrong rows of 60 (accuracy 0.767)

The trace column quotes the flags recorded in the result row (all rows also carry `decided:v1`, `prompt:agent-v1/verifier-v1`, `reqtext:catalog`). "Why the agent chose that span" is not recorded for any row.

| # | Item | Req | True | S said | Cause group | Level | Trace (recorded flag) and reading |
|---|---|---|---|---|---|---|---|
| 1 | bl_negative_quantity_vuln | 2.2.1 | Violated | Insufficient | Evidence validation | C | `logged:violated_claim_rejected:no_logic_in_span`: the agent claimed Violated, the validator rejected the cited lines because they contain no call, comparison, raise, assert, boolean operation or await (`has_logic` in `evidence.py`). |
| 2 | bl_refund_limit_vuln | 2.2.3 | Violated | Insufficient | Evidence validation | C | same flag |
| 3 | cors_allowed_origins_vuln | 3.4.2 | Violated | Insufficient | Evidence validation | C | same flag |
| 4 | idor_document_delete_vuln | 8.2.2 | Violated | Insufficient | Evidence validation | C | same flag |
| 5 | authn_password_change_secure | 6.2.3 | Satisfied | Insufficient | Evidence validation | C | `logged:satisfied_claim_rejected:no_logic_in_span`: same rule applied to a Satisfied claim on safe code. |
| 6 | file_download_traversal_secure | 5.3.2 | Satisfied | Insufficient | Semgrep vs LLM | C | `conflict:static_vs_llm` (same item was Violated in run 1) |
| 7 | inj_sql_order_by_secure | 1.2.4 | Satisfied | Insufficient | Semgrep vs LLM | C | `conflict:static_vs_llm` |
| 8 | secrets_api_key_query_secure | 4.2.1 | Satisfied | Insufficient | Semgrep vs LLM | C | `conflict:static_vs_llm` |
| 9 | cors_allowed_origins_secure | 3.4.2 | Satisfied | Insufficient | Context | C | `satisfied_blocked_by_unread_code` (the middleware is recorded as unread code; the same blocker as row 5 of the run 1 table) |
| 10 | fla_inc_policy_client | 8.2.1 | Insufficient | Satisfied | Context | I | no flag beyond the standard ones: nothing blocked Satisfied although the decisive policy lives in an external client (same item and same wrong answer as run 1 row 4). |
| 11 | idor_inc_policy | 8.2.2 | Insufficient | Satisfied | Context | I | no flag: same pattern |
| 12 | idor_inc_repo | 8.2.2 | Insufficient | Satisfied | Context | I | no flag: same pattern |
| 13 | idor_inc_remote | 8.2.2 | Insufficient | Violated | Context | I | no flag: a definite answer on an incomplete item |
| 14 | ssrf_url_preview_secure | 1.3.6 | Satisfied | Violated | LLM reasoning | I | no flag, no static finding recorded: agent, verifier and the second sample agreed on Violated for code the label calls safe (run 1 had stopped the same wrong claim with `needs_two_samples`; here it got through). |

Grouped:

| Cause group | Rows | Count | Certainty |
|---|---|---|---|
| Evidence validation (cited span has no logic) | 1-5 | 5 | C for all five |
| Semgrep vs LLM conflict (safe code that pattern-matches) | 6-8 | 3 | C |
| Context (unread or external code) | 9-13 | 5 | C for 1, I for 4 |
| LLM reasoning | 14 | 1 | I |
| External service (API errors) | none left | 0 | all error rows were resumed, see below |
| Derivation, benchmark label ambiguity | none confirmed | 0 | row 13 may be borderline like run 1 row 17 (`bl_inc_ledger`), but this is not tested |

Direction of the errors: **0 false assurance** (no Violated item answered Satisfied); 9 Insufficient Evidence answers on items with a definite truth (5 Violated, 4 Satisfied); 4 definite answers on incomplete items (3 Satisfied, 1 Violated); 1 Satisfied item called Violated.

What is new compared with the original analysis:
1. **Evidence validation is now a confirmed cause (5 rows, level C).** The original table had "none confirmed, cannot be excluded for rows 12-14". Run 2 shows it for the same items `bl_negative_quantity_vuln` and `bl_refund_limit_vuln` (those two were level U in run 1). It is the largest group. Reading (inferred, not recorded): a Violated claim about a *missing* check has to cite lines that exist, and lines without a call or comparison are refused by design, so the safe default turns the claim into Insufficient Evidence.
2. The one false assurance of run 1 (`bl_order_ship_state_vuln`, Satisfied) is Violated (correct) in run 2; the run-to-run change is described below, not explained.
3. Context errors on incomplete items are the same pattern as in run 1 (rows 2-4 there): a definite answer when the decisive control is behind an external call that is not a blocker.

## B2 (one LLM prompt, same model): 7 wrong rows of 60 (accuracy 0.883)

B2 returns only a verdict, so no trace exists beyond the verdict and `reqtext:catalog`; causes are therefore described by item type, not proven.

| Item | Req | True | B2 said | Note |
|---|---|---|---|---|
| ssrf_webhook_register_vuln | 1.3.6 | Violated | **Satisfied** | the only false assurance of B2 (1 of 26) |
| idor_ticket_attachment_secure | 8.2.2 | Satisfied | Violated | wrong definite answer on safe code |
| bl_inc_ledger | 2.2.3 | Insufficient | Violated | incomplete item (borderline label, see run 1 row 17) |
| fla_inc_policy_client | 8.2.1 | Insufficient | Satisfied | incomplete item; S run 2 also wrong |
| fla_inc_reexport | 8.2.1 | Insufficient | Satisfied | incomplete item |
| idor_inc_policy | 8.2.2 | Insufficient | Satisfied | incomplete item; S run 2 also wrong |
| idor_inc_remote | 8.2.2 | Insufficient | Violated | incomplete item; S run 2 also wrong |

5 of B2's 7 errors are definite answers on incomplete items (B2 abstained on 3 of 8 incomplete items); on the 52 answerable items B2 has 2 errors and never abstains. S run 2 has 9 abstentions on answerable items (rows 1-9 above), which is where S loses accuracy; this is arithmetic on two single runs and does not show that S would have been right on them.

## S run 1 vs S run 2: what changed on the same items

Wrong in both runs (9 items): `bl_negative_quantity_vuln`, `bl_refund_limit_vuln`, `cors_allowed_origins_secure`, `cors_allowed_origins_vuln`, `file_download_traversal_secure`, `fla_inc_policy_client`, `inj_sql_order_by_secure`, `secrets_api_key_query_secure`, `ssrf_url_preview_secure`. Wrong only in run 1 (9 items): `bl_inc_coupon`, `bl_inc_fulfilment`, `bl_inc_ledger`, `bl_order_ship_state_vuln`, `file_upload_name_secure`, `inj_cmd_label_secure`, `inj_sql_search_secure`, `ssrf_image_proxy_secure`, `ssrf_url_preview_vuln`. Wrong only in run 2 (5 items): `authn_password_change_secure`, `idor_document_delete_vuln`, `idor_inc_policy`, `idor_inc_remote`, `idor_inc_repo`. (Run 1 has 18 wrong rows after its resume; the table above lists 19 from before the resume.)

Two things differ between the runs at once: the requirement text (run 1 id only, run 2 real wording) and ordinary model non-determinism. With one run each these cannot be separated, so **no change above is attributed to the text fix**. The 9 items that are wrong in both runs are the stable failures; the 14 items that flip are a rough sign of run-to-run noise on a 60-row set (a different set of 5 wrong rows appears in run 2).

## Run 1 rows that were API errors (original table rows 18-19), after the resume

`file_upload_name_vuln` (row 18) is now Violated, correct. `ssrf_url_preview_vuln` (row 19) is now Insufficient Evidence, still wrong but no longer an API error (so the original "understates the system" remark applies to one row, not two).

## API errors per run (from the checkpoints; error rows were counted, resumed with `--resume`, and none was hidden)

| Run | Error rows in the final result | Error rows recorded over all attempts | Note |
|---|---|---|---|
| S run 1 | 0 | 2 | both `agent:model_error`, resumed |
| S run 2 | 0 | 8 | 429/503 on the free tier; resumed after a key change; one row failed twice |
| B2 | 0 | 0 | |
| Live injection run | 4 of 26 rows unanswered | 4, retried once (attempt 2), all 4 failed again with 429 | see `docs/results_injection_live.md` |

## What this refresh does not do

It does not change or tune anything. The ideas that follow (for example letting a Violated claim about a missing check cite the surrounding control-flow lines, or abstaining when a route calls an external policy client) would be derived from test-set errors and must be a **new configuration**, checked on the dev split or on new items and reported next to the old numbers. The 5 `no_logic_in_span` rows are the strongest candidate for such a configuration, so it is flagged here rather than acted on. S v2 (decision v2, inert-evidence check) has not been run live and is not covered by this analysis.
