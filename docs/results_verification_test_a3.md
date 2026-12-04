# Verification results: system A3, split test, 60 items, 1 run(s), model gemini-3.5-flash-lite / verifier gemini-3.1-flash-lite

| metric | mean | min | max |
|---|---|---|---|
| accuracy | 0.850 | 0.850 | 0.850 |
| macro_f1 | 0.608 | 0.608 | 0.608 |
| violation_precision | 0.897 | 0.897 | 0.897 |
| violation_recall | 1.000 | 1.000 | 1.000 |
| false_assurance_rate | 0.000 | 0.000 | 0.000 |
| unsafe_satisfied_rate | 0.194 | 0.194 | 0.194 |
| abstention_rate | 0.000 | 0.000 | 0.000 |
| incomplete_recall | 0.000 | 0.000 | 0.000 |
| mean_seconds | 16.257 | 16.257 | 16.257 |
| total_cost_usd | 0.281 | 0.281 | 0.281 |

## Errors (worst first, last run)

| item | requirement | truth | predicted | flags |
|---|---|---|---|---|
| bl_inc_coupon | v5.0.0-2.3.2 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:forced_bina |
| bl_inc_fulfilment | v5.0.0-2.3.1 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:forced_bina |
| fla_inc_policy_client | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:forced_bina |
| fla_inc_reexport | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:forced_bina |
| idor_inc_policy | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:forced_bina |
| idor_inc_repo | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:forced_bina |
| ssrf_url_preview_secure | v5.0.0-1.3.6 | Satisfied | Violated | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:forced_bina |
| bl_inc_ledger | v5.0.0-2.2.3 | Insufficient Evidence | Violated | logged:violated_claim_rejected:no_logic_in_span, decided:v1, prompt:agent-v1/verifier-v1,  |
| idor_inc_remote | v5.0.0-8.2.2 | Insufficient Evidence | Violated | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:forced_bina |
