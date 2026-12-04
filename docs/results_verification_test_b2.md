# Verification results: system B2, split test, 60 items, 1 run(s), model gemini-3.5-flash-lite / verifier gemini-3.1-flash-lite

| metric | mean | min | max |
|---|---|---|---|
| accuracy | 0.883 | 0.883 | 0.883 |
| macro_f1 | 0.793 | 0.793 | 0.793 |
| violation_precision | 0.893 | 0.893 | 0.893 |
| violation_recall | 0.962 | 0.962 | 0.962 |
| false_assurance_rate | 0.038 | 0.038 | 0.038 |
| unsafe_satisfied_rate | 0.138 | 0.138 | 0.138 |
| abstention_rate | 0.050 | 0.050 | 0.050 |
| incomplete_recall | 0.375 | 0.375 | 0.375 |
| mean_seconds | 1.155 | 1.155 | 1.155 |
| total_cost_usd | 0.000 | 0.000 | 0.000 |

## Errors (worst first, last run)

| item | requirement | truth | predicted | flags |
|---|---|---|---|---|
| ssrf_webhook_register_vuln | v5.0.0-1.3.6 | Violated | Satisfied | reqtext:catalog |
| fla_inc_policy_client | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | reqtext:catalog |
| fla_inc_reexport | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | reqtext:catalog |
| idor_inc_policy | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | reqtext:catalog |
| idor_ticket_attachment_secure | v5.0.0-8.2.2 | Satisfied | Violated | reqtext:catalog |
| bl_inc_ledger | v5.0.0-2.2.3 | Insufficient Evidence | Violated | reqtext:catalog |
| idor_inc_remote | v5.0.0-8.2.2 | Insufficient Evidence | Violated | reqtext:catalog |
