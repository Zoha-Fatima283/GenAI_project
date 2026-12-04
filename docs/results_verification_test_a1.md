# Verification results: system A1, split test, 60 items, 1 run(s), model gemini-3.5-flash-lite / verifier gemini-3.1-flash-lite

| metric | mean | min | max |
|---|---|---|---|
| accuracy | 0.800 | 0.800 | 0.800 |
| macro_f1 | 0.720 | 0.720 | 0.720 |
| violation_precision | 0.920 | 0.920 | 0.920 |
| violation_recall | 0.885 | 0.885 | 0.885 |
| false_assurance_rate | 0.000 | 0.000 | 0.000 |
| unsafe_satisfied_rate | 0.087 | 0.087 | 0.087 |
| abstention_rate | 0.200 | 0.200 | 0.200 |
| incomplete_recall | 0.500 | 0.500 | 0.500 |
| mean_seconds | 12.050 | 12.050 | 12.050 |
| total_cost_usd | 0.127 | 0.127 | 0.127 |

## Errors (worst first, last run)

| item | requirement | truth | predicted | flags |
|---|---|---|---|---|
| fla_inc_policy_client | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:no_retrieva |
| idor_inc_repo | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:no_retrieva |
| bl_inc_ledger | v5.0.0-2.2.3 | Insufficient Evidence | Violated | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:no_retrieva |
| bl_negative_quantity_vuln | v5.0.0-2.2.1 | Violated | Insufficient Evidence | logged:violated_claim_rejected:no_logic_in_span, decided:v1, prompt:agent-v1/verifier-v1,  |
| bl_refund_limit_vuln | v5.0.0-2.2.3 | Violated | Insufficient Evidence | logged:violated_claim_rejected:no_logic_in_span, decided:v1, prompt:agent-v1/verifier-v1,  |
| cors_allowed_origins_secure | v5.0.0-3.4.2 | Satisfied | Insufficient Evidence | satisfied_blocked_by_unread_code, decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3. |
| cors_allowed_origins_vuln | v5.0.0-3.4.2 | Violated | Insufficient Evidence | logged:violated_claim_rejected:no_logic_in_span, decided:v1, prompt:agent-v1/verifier-v1,  |
| file_download_traversal_secure | v5.0.0-5.3.2 | Satisfied | Insufficient Evidence | conflict:static_vs_llm, decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-li |
| idor_inc_remote | v5.0.0-8.2.2 | Insufficient Evidence | Violated | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, ablation:no_retrieva |
| inj_sql_order_by_secure | v5.0.0-1.2.4 | Satisfied | Insufficient Evidence | conflict:static_vs_llm, decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-li |
| secrets_api_key_query_secure | v5.0.0-14.2.1 | Satisfied | Insufficient Evidence | conflict:static_vs_llm, decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-li |
| ssrf_image_proxy_secure | v5.0.0-1.3.6 | Satisfied | Insufficient Evidence | logged:violated_claim_rejected:verifier_disagrees, decided:v1, prompt:agent-v1/verifier-v1 |
