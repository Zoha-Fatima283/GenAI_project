# Results index: every number and the file it comes from

Rule: a number may appear in the README, the paper or a slide only if it is in one of the files below. "Not run" means no number exists.

## Verification (60-item frozen test split unless stated)

| Configuration | Status | File | Key numbers (from the file) | Caveats |
|---|---|---|---|---|
| **B1** Semgrep only | measured, 1 run | `results_verification_test_b1.md/.json` | accuracy 0.350, macro-F1 0.354, violation precision 0.700, recall 0.269, false assurance 0.077, unsafe-Satisfied 0.250, abstention 0.700, incomplete recall 1.000, cost 0 | single run |
| **S** full tool, run 1 (decision v1) | measured, 1 run, 58 of 60 rows clean | `results_verification_test_s_run1.md/.json` | accuracy 0.683, macro-F1 0.624, violation precision 0.833, recall 0.769, false assurance 0.038, unsafe-Satisfied 0.190, abstention 0.250, incomplete recall 0.500, cost 0.141 USD (**understated**) | 2 rows API errors (`agent:model_error`); 49 of 60 rows recovered from a console log after a checkpoint was deleted by mistake: no cost, no flags; cost computed with the old prices (`pricing_check.md`); macro-F1 target 0.80 **not met** |
| S under decision v2 (`INERT_EVIDENCE_CHECK=true`) | **not run** | | | separate configuration; do not mix with v1 rows |
| S run 1 re-run of the 2 error rows (`--resume`) | **not done** | | | needs a Gemini key |
| **B2** one LLM prompt | not run | | | |
| **B3** | not run | | | |
| **A1, A2, A3** ablations | not run | | | |
| S, B1, B2 with `--answerable-only` (52 items) | not run | | | |
| S run 2 and 3 | not run | | | state "one run per configuration, run-to-run variance not measured" |
| B1 on the 20 dev items | measured | `results_verification_dev_B1.md` | accuracy 0.700, macro-F1 0.669 | dev split, Semgrep only |

Models for the measured S run: `gemini-3.5-flash-lite` (agent), `gemini-3.1-flash-lite` (verifier), free tier, `--pause` as in the run log. The repository defaults (`securespec/config.py`) differ (`gemini-3.6-flash`): pass `--model` and `--verifier-model` explicitly and record them.

## Other results

| Item | Status | File |
|---|---|---|
| Error analysis of S run 1 (19 wrong rows by cause) | done, from the files above | `error_analysis_test_s_run1.md` |
| Prompt injection, offline (42 attack cases) | run, passing | `prompt_injection.md`, `tests/test_verify_agent.py`, `tests/test_verify_injection_extra.py` |
| Prompt injection against the real models | script written, **not run** | `scripts/run_injection_live.py` |
| Retrieval on 17 dev descriptions (Recall@10 0.902 with tag filter) | measured earlier | `results_retrieval.md` |
| Derivation evaluation on 50 descriptions | **not run**; gold lists AI-labelled | `results_derivation.md` |
| Alembic on real PostgreSQL | verified (not via compose) | `database_verification.md` |
| Price check | done | `pricing_check.md` |
| Usability test | protocol only, **no sessions** | `usability_protocol.md` |
| GitHub App, real PR comment | **not done** | |
| Public deployment | **not done** | |

## Provenance of labels (applies to every verification and derivation number)

Test items and truth labels were drafted and labelled by an AI assistant and confirmed by exploit tests (`tests/test_benchmark_exploits.py`). There were no independent human labellers, so there is no inter-annotator agreement and no kappa. The derivation gold lists were also written by an AI assistant.
