<!-- Measured offline on the 20 dev items with Semgrep 1.187.0 (no model involved). B1 = Semgrep only. -->
# Verification results: system B1, split dev, 20 items, 1 run(s)

| metric | mean | min | max |
|---|---|---|---|
| accuracy | 0.700 | 0.700 | 0.700 |
| macro_f1 | 0.669 | 0.669 | 0.669 |
| violation_precision | 1.000 | 1.000 | 1.000 |
| violation_recall | 0.750 | 0.750 | 0.750 |
| false_assurance_rate | 0.000 | 0.000 | 0.000 |
| unsafe_satisfied_rate | 0.250 | 0.250 | 0.250 |
| abstention_rate | 0.300 | 0.300 | 0.300 |
| incomplete_recall | 0.500 | 0.500 | 0.500 |
| mean_seconds | 0.000 | 0.000 | 0.000 |
| total_cost_usd | 0.000 | 0.000 | 0.000 |

## Errors (worst first, last run)

| item | requirement | truth | predicted | flags |
|---|---|---|---|---|
| jwt_unresolved_config | v5.0.0-9.1.2 | Insufficient Evidence | Satisfied |  |
| sql_unresolved_helper | v5.0.0-1.2.4 | Insufficient Evidence | Satisfied |  |
| idor_safe | v5.0.0-8.2.2 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run |
| idor_vuln | v5.0.0-8.2.2 | Violated | Insufficient Evidence | b1:no_rule_or_not_run |
| rbac_safe | v5.0.0-8.2.1 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run |
| rbac_vuln | v5.0.0-8.2.1 | Violated | Insufficient Evidence | b1:no_rule_or_not_run |
