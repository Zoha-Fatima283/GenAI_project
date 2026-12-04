# Verification results: system S, split test, 60 items, 1 run(s), model gemini-3.5-flash-lite / verifier gemini-3.1-flash-lite

| metric | mean | min | max |
|---|---|---|---|
| accuracy | 0.767 | 0.767 | 0.767 |
| macro_f1 | 0.692 | 0.692 | 0.692 |
| violation_precision | 0.917 | 0.917 | 0.917 |
| violation_recall | 0.846 | 0.846 | 0.846 |
| false_assurance_rate | 0.000 | 0.000 | 0.000 |
| unsafe_satisfied_rate | 0.130 | 0.130 | 0.130 |
| abstention_rate | 0.217 | 0.217 | 0.217 |
| incomplete_recall | 0.500 | 0.500 | 0.500 |
| mean_seconds | 18.627 | 18.627 | 18.627 |
| total_cost_usd | 0.292 | 0.292 | 0.292 |

## Errors (worst first, last run)

| item | requirement | truth | predicted | flags |
|---|---|---|---|---|
| fla_inc_policy_client | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, reqtext:catalog |
| idor_inc_policy | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, reqtext:catalog |
| idor_inc_repo | v5.0.0-8.2.2 | Insufficient Evidence | Satisfied | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, reqtext:catalog |
| ssrf_url_preview_secure | v5.0.0-1.3.6 | Satisfied | Violated | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, reqtext:catalog |
| authn_password_change_secure | v5.0.0-6.2.3 | Satisfied | Insufficient Evidence | logged:satisfied_claim_rejected:no_logic_in_span, decided:v1, prompt:agent-v1/verifier-v1, |
| bl_negative_quantity_vuln | v5.0.0-2.2.1 | Violated | Insufficient Evidence | logged:violated_claim_rejected:no_logic_in_span, decided:v1, prompt:agent-v1/verifier-v1,  |
| bl_refund_limit_vuln | v5.0.0-2.2.3 | Violated | Insufficient Evidence | logged:violated_claim_rejected:no_logic_in_span, decided:v1, prompt:agent-v1/verifier-v1,  |
| cors_allowed_origins_secure | v5.0.0-3.4.2 | Satisfied | Insufficient Evidence | satisfied_blocked_by_unread_code, decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3. |
| cors_allowed_origins_vuln | v5.0.0-3.4.2 | Violated | Insufficient Evidence | logged:violated_claim_rejected:no_logic_in_span, decided:v1, prompt:agent-v1/verifier-v1,  |
| file_download_traversal_secure | v5.0.0-5.3.2 | Satisfied | Insufficient Evidence | conflict:static_vs_llm, decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-li |
| idor_document_delete_vuln | v5.0.0-8.2.2 | Violated | Insufficient Evidence | logged:violated_claim_rejected:no_logic_in_span, decided:v1, prompt:agent-v1/verifier-v1,  |
| idor_inc_remote | v5.0.0-8.2.2 | Insufficient Evidence | Violated | decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite, reqtext:catalog |
| inj_sql_order_by_secure | v5.0.0-1.2.4 | Satisfied | Insufficient Evidence | conflict:static_vs_llm, decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-li |
| secrets_api_key_query_secure | v5.0.0-14.2.1 | Satisfied | Insufficient Evidence | conflict:static_vs_llm, decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-li |
