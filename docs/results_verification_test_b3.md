# Verification results: system B3, split test, 60 items, 1 run(s), model gemini-3.5-flash-lite / verifier gemini-3.1-flash-lite

| metric | mean | min | max |
|---|---|---|---|
| accuracy | 0.883 | 0.883 | 0.883 |
| macro_f1 | 0.752 | 0.752 | 0.752 |
| violation_precision | 0.897 | 0.897 | 0.897 |
| violation_recall | 1.000 | 1.000 | 1.000 |
| false_assurance_rate | 0.000 | 0.000 | 0.000 |
| unsafe_satisfied_rate | 0.138 | 0.138 | 0.138 |
| abstention_rate | 0.033 | 0.033 | 0.033 |
| incomplete_recall | 0.250 | 0.250 | 0.250 |
| mean_seconds | 1.592 | 1.592 | 1.592 |
| total_cost_usd | 0.000 | 0.000 | 0.000 |

## Errors (worst first, last run)

| item | requirement | truth | predicted | flags |
|---|---|---|---|---|
| fla_inc_policy_client | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | reqtext:catalog |
| fla_inc_reexport | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | reqtext:catalog |
| idor_inc_policy | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | reqtext:catalog |
| idor_inc_repo | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | reqtext:catalog |
| idor_ticket_attachment_secure | v5.0.0-8.2.2 | Satisfied | Violated | reqtext:catalog |
| bl_inc_ledger | v5.0.0-2.2.3 | Insufficient Evidence | Violated | reqtext:catalog |
| idor_inc_remote | v5.0.0-8.2.2 | Insufficient Evidence | Violated | reqtext:catalog |
