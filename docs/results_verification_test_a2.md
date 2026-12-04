# Verification results: system A2, split test, 60 items, 1 run(s), model gemini-3.5-flash-lite / verifier gemini-3.1-flash-lite

| metric | mean | min | max |
|---|---|---|---|
| accuracy | 0.867 | 0.867 | 0.867 |
| macro_f1 | 0.739 | 0.739 | 0.739 |
| violation_precision | 0.839 | 0.839 | 0.839 |
| violation_recall | 1.000 | 1.000 | 1.000 |
| false_assurance_rate | 0.000 | 0.000 | 0.000 |
| unsafe_satisfied_rate | 0.111 | 0.111 | 0.111 |
| abstention_rate | 0.033 | 0.033 | 0.033 |
| incomplete_recall | 0.250 | 0.250 | 0.250 |
| mean_seconds | 3.855 | 3.855 | 3.855 |
| total_cost_usd | 0.182 | 0.182 | 0.182 |

## Errors (worst first, last run)

| item | requirement | truth | predicted | flags |
|---|---|---|---|---|
| fla_inc_policy_client | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | ablation:no_validation, reqtext:catalog |
| idor_inc_policy | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | ablation:no_validation, reqtext:catalog |
| idor_inc_repo | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | ablation:no_validation, reqtext:catalog |
| authn_token_expiry_secure | v5.0.0-9.2.1 | Satisfied | Violated | ablation:no_validation, reqtext:catalog |
| ssrf_url_preview_secure | v5.0.0-1.3.6 | Satisfied | Violated | ablation:no_validation, reqtext:catalog |
| bl_inc_fulfilment | v5.0.0-2.3.1 | Insufficient Evidence | Violated | ablation:no_validation, reqtext:catalog |
| bl_inc_ledger | v5.0.0-2.2.3 | Insufficient Evidence | Violated | ablation:no_validation, reqtext:catalog |
| idor_inc_remote | v5.0.0-8.2.2 | Insufficient Evidence | Violated | ablation:no_validation, reqtext:catalog |
