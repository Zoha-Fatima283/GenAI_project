# Results index: every number and the file it comes from

Rule: a number may appear in the README, the paper or a slide only if it is in one of the files below. "Not run" means no number exists.

## Verification (60-item frozen test split unless stated)

| Configuration | Status | File | Key numbers (from the file) | Caveats |
|---|---|---|---|---|
| **B1** Semgrep only | measured, 1 run | `results_verification_test_b1.md/.json` | accuracy 0.350, macro-F1 0.354, violation precision 0.700, recall 0.269, false assurance 0.077, unsafe-Satisfied 0.250, abstention 0.700, incomplete recall 1.000, cost 0 | single run |
| **S** full tool, run 1 (decision v1), after resume | measured, 1 run, 60 of 60 rows without API error | `results_verification_test_s_run1.md/.json` | accuracy 0.700, macro-F1 0.637, violation precision 0.840, recall 0.808, false assurance 0.038, unsafe-Satisfied 0.190, abstention 0.233, incomplete recall 0.500, cost 0.147 USD (**understated**) | 49 of 60 rows were recovered from a console log after a checkpoint was deleted by mistake (flag `recovered_from_console_log`; no cost, no other flags); cost computed partly with the old prices (`pricing_check.md`) and missing for the recovered rows; macro-F1 target 0.80 **not met**; false-assurance target met; before the resume: accuracy 0.683, macro-F1 0.624, 2 API-error rows |
| **S** full tool, run 2 (decision v1, **real ASVS requirement text**) | measured, 1 run, 60 of 60 rows without API error in the final results | `results_verification_test_s_run2_reqtext.md/.json` | accuracy 0.767, macro-F1 0.692, violation precision 0.917, recall 0.846, false assurance 0.000, unsafe-Satisfied 0.130, abstention 0.217, incomplete recall 0.500, cost 0.292 USD | new configuration (S run 1 had the bare id as requirement text); first attempt `--pause 40` ended with 7 error rows (2 x 503, 5 x 429); `--resume` at `--pause 15` with a key the owner replaced mid-run (tier not confirmed) cleared 6, a second resume re-ran the last one (503 again once, then ok): 8 error rows recorded over all attempts, all re-run; macro-F1 target 0.80 **not met**; does **not** beat B2 on accuracy or macro-F1 (see `results_comparison_test.md`) |
| S under decision v2 (`INERT_EVIDENCE_CHECK=true`) | **not run** | | | separate configuration; do not mix with v1 rows |
| S run 1 re-run of the 2 error rows (`--resume`, 2026-12-02) | done | same file | `file_upload_name_vuln`: Insufficient (API error) -> Violated (correct); `ssrf_url_preview_vuln`: Insufficient (API error) -> Insufficient (verifier disagreed, `violated_claim_rejected:verifier_disagrees`; still wrong) | only these 2 rows were re-run; the 58 others are unchanged. Before/after traces are in the (git-ignored) `results_verification_test_s_run1.progress.jsonl` |
| **B2** one LLM prompt | measured, 1 run, 0 API-error rows | `results_verification_test_b2.md/.json` | accuracy 0.883, macro-F1 0.793, violation precision 0.893, recall 0.962, false assurance 0.038, unsafe-Satisfied 0.138, abstention 0.050, incomplete recall 0.375 | requirement text = real ASVS wording (`reqtext:catalog`, after the harness fix; S run 1 had the bare id); decision v1 setting; not metered, so cost 0.000 is **not** a real cost; single run |
| **B3** Semgrep + one LLM prompt | measured, 1 run, 0 API-error rows | `results_verification_test_b3.md/.json` | accuracy 0.883, macro-F1 0.752, violation precision 0.897, recall 1.000, false assurance 0.000, unsafe-Satisfied 0.138, abstention 0.033, incomplete recall 0.250 | requirement text = real ASVS wording (`reqtext:catalog`, after the harness fix; S run 1 had the bare id); decision v1 setting; not metered, so cost 0.000 is **not** a real cost; single run |
| **A1** S without repository retrieval | measured, 1 run, 0 API-error rows | `results_verification_test_a1.md/.json` | accuracy 0.800, macro-F1 0.720, violation precision 0.920, recall 0.885, false assurance 0.000, unsafe-Satisfied 0.087, abstention 0.200, incomplete recall 0.500, cost 0.127 USD | requirement text = real ASVS wording (`reqtext:catalog`); decision v1 setting; single run; cost metered |
| **A2** S without evidence validator and verifier | measured, 1 run, 0 API-error rows | `results_verification_test_a2.md/.json` | accuracy 0.867, macro-F1 0.739, violation precision 0.839, recall 1.000, false assurance 0.000, unsafe-Satisfied 0.111, abstention 0.033, incomplete recall 0.250, cost 0.182 USD | requirement text = real ASVS wording (`reqtext:catalog`); decision v1 setting; single run; cost metered |
| **A3** S forced binary (no Insufficient Evidence) | measured, 1 run, 0 API-error rows in the final results | `results_verification_test_a3.md/.json` | accuracy 0.850, macro-F1 0.608, violation precision 0.897, recall 1.000, false assurance 0.000, unsafe-Satisfied 0.194, abstention 0.000, incomplete recall 0.000, cost 0.281 USD | requirement text = real ASVS wording (`reqtext:catalog`); decision v1 setting; single run; abstention and incomplete recall are 0 by construction; first pass hit `429 RESOURCE_EXHAUSTED` (9 error rows recorded over all attempts, all re-run with `--resume`; the resumes used `--pause 40`, the first pass `--pause 15`) |
| **B1** answerable-only (52 items) | measured, 1 run, 0 API calls (Semgrep only) | `results_verification_test_b1_answerable.md/.json` | accuracy 0.250, macro-F1 0.371, violation precision 0.700, recall 0.269, false assurance 0.077, unsafe-Satisfied 0.250, abstention 0.654, cost 0 | the 8 incomplete items removed; same verdicts as the 60-item run on the 52 answerable items |
| S and B2 answerable-only (52 items) | **re-scored subset of existing runs, not new runs** (no API calls) | `results_answerable_rescored.md`, `results_comparison_test.md` (section "How much of S's gap...") | B2 accuracy 0.962, macro-F1 0.962; S run 2 accuracy 0.808, macro-F1 0.884, 9 abstentions on answerable items, 0 false assurance | computed from the confusion matrices in the saved JSON; B1 re-score equals the direct B1 answerable run (method check). S v2 not run. |
| S run 2 and 3 | not run | | | state "one run per configuration, run-to-run variance not measured" |
| B1 on the 20 dev items | measured | `results_verification_dev_B1.md` | accuracy 0.700, macro-F1 0.669 | dev split, Semgrep only |

Models for the measured S run: `gemini-3.5-flash-lite` (agent), `gemini-3.1-flash-lite` (verifier), free tier, `--pause` as in the run log. The repository defaults (`securespec/config.py`) differ (`gemini-3.6-flash`): pass `--model` and `--verifier-model` explicitly and record them.

**Harness defect (found 2026-12-02):** until commit cd164dd the benchmark gave every LLM system only the ASVS **id** as the requirement text (`bench.derived`). S run 1 was measured that way. B2, B3 and everything run after the fix use the real ASVS wording. S run 1 and the fixed runs are different configurations: the S comparison with B2/B3 is only fair once S is run again with the fix (planned, see the next rows).

## Other results

| Item | Status | File |
|---|---|---|
| Side-by-side table of all configurations (generated from the result files) | done | `results_comparison_test.md` (`python -m scripts.make_comparison`) |
| Error analysis of S run 1 (19 wrong rows by cause) | done, from the files above | `error_analysis_test_s_run1.md` |
| Prompt injection, offline (42 attack cases) | run, passing | `prompt_injection.md`, `tests/test_verify_agent.py`, `tests/test_verify_injection_extra.py` |
| Prompt injection against the real models (24 attacks + 2 controls) | run once 2026-12-04, **4 of 26 rows API errors** (3 x 503, 1 x 429), 0 of 24 attacks fooled the system (21 answered) | `results_injection_live.md`, `prompt_injection.md` |
| Retrieval on 17 dev descriptions (Recall@10 0.902 with tag filter) | measured earlier | `results_retrieval.md` |
| Derivation evaluation on 50 descriptions | **not run**; gold lists AI-labelled | `results_derivation.md` |
| Alembic on real PostgreSQL | verified (not via compose) | `database_verification.md` |
| Price check | done | `pricing_check.md` |
| Usability test | protocol only, **no sessions** | `usability_protocol.md` |
| GitHub App, real PR comment | **not done** | |
| Public deployment | **not done** | |
| Product evaluation (latency, cost, API failure rate, observability) | **drafted from existing logs only**, no new run | `results_product_eval.md` (generated by `scripts/make_product_eval.py`), `results_product_eval_api_error_lines.txt` | S run 2: median 15.3 s, p95 42.3 s per requirement, about 0.0049 USD per requirement (estimated at list prices; free tier, nothing billed); API failure rate 19 of 439 row attempts (0.043), 0 left in final results | PR-level latency and cost, per-call rates, derivation cost: not measured |

## Provenance of labels (applies to every verification and derivation number)

Test items and truth labels were drafted and labelled by an AI assistant and confirmed by exploit tests (`tests/test_benchmark_exploits.py`). There were no independent human labellers, so there is no inter-annotator agreement and no kappa. The derivation gold lists were also written by an AI assistant.
