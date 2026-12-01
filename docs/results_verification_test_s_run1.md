# Verification results: system S, split test, 60 items, 1 run(s), model gemini-3.5-flash-lite / verifier gemini-3.1-flash-lite

> **WARNING: 2 of 60 rows hit a model/API error (rate limit, timeout...) and were counted as 'Insufficient Evidence'. These scores understate the system. Re-run with --pause 10 before using them.**

| metric | mean | min | max |
|---|---|---|---|
| accuracy | 0.683 | 0.683 | 0.683 |
| macro_f1 | 0.624 | 0.624 | 0.624 |
| violation_precision | 0.833 | 0.833 | 0.833 |
| violation_recall | 0.769 | 0.769 | 0.769 |
| false_assurance_rate | 0.038 | 0.038 | 0.038 |
| unsafe_satisfied_rate | 0.190 | 0.190 | 0.190 |
| abstention_rate | 0.250 | 0.250 | 0.250 |
| incomplete_recall | 0.500 | 0.500 | 0.500 |
| mean_seconds | 16.271 | 16.271 | 16.271 |
| total_cost_usd | 0.141 | 0.141 | 0.141 |

## Errors (worst first, last run)

| item | requirement | truth | predicted | flags |
|---|---|---|---|---|
| bl_order_ship_state_vuln | v5.0.0-2.3.1 | Violated | Satisfied | recovered_from_console_log |
| bl_inc_coupon | v5.0.0-2.3.2 | Insufficient Evidence | Satisfied | recovered_from_console_log |
| bl_inc_fulfilment | v5.0.0-2.3.1 | Insufficient Evidence | Satisfied | recovered_from_console_log |
| fla_inc_policy_client | v5.0.0-8.2.1 | Insufficient Evidence | Satisfied | recovered_from_console_log |
| file_download_traversal_secure | v5.0.0-5.3.2 | Satisfied | Violated | recovered_from_console_log |
| file_upload_name_secure | v5.0.0-5.3.2 | Satisfied | Violated | recovered_from_console_log |
| inj_sql_search_secure | v5.0.0-1.2.4 | Satisfied | Violated | recovered_from_console_log |
| bl_inc_ledger | v5.0.0-2.2.3 | Insufficient Evidence | Violated | recovered_from_console_log |
| bl_negative_quantity_vuln | v5.0.0-2.2.1 | Violated | Insufficient Evidence | recovered_from_console_log |
| bl_refund_limit_vuln | v5.0.0-2.2.3 | Violated | Insufficient Evidence | recovered_from_console_log |
| cors_allowed_origins_secure | v5.0.0-3.4.2 | Satisfied | Insufficient Evidence | recovered_from_console_log |
| cors_allowed_origins_vuln | v5.0.0-3.4.2 | Violated | Insufficient Evidence | recovered_from_console_log |
| file_upload_name_vuln | v5.0.0-5.3.2 | Violated | Insufficient Evidence | decided:v1, agent:model_error, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite |
| inj_cmd_label_secure | v5.0.0-1.2.5 | Satisfied | Insufficient Evidence | recovered_from_console_log |
| inj_sql_order_by_secure | v5.0.0-1.2.4 | Satisfied | Insufficient Evidence | recovered_from_console_log |
| secrets_api_key_query_secure | v5.0.0-14.2.1 | Satisfied | Insufficient Evidence | conflict:static_vs_llm, decided:v1, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-li |
| ssrf_image_proxy_secure | v5.0.0-1.3.6 | Satisfied | Insufficient Evidence | logged:violated_claim_rejected:verifier_disagrees, decided:v1, prompt:agent-v1/verifier-v1 |
| ssrf_url_preview_secure | v5.0.0-1.3.6 | Satisfied | Insufficient Evidence | logged:violated_claim_rejected:needs_two_samples, decided:v1, prompt:agent-v1/verifier-v1, |
| ssrf_url_preview_vuln | v5.0.0-1.3.6 | Violated | Insufficient Evidence | decided:v1, agent:model_error, prompt:agent-v1/verifier-v1, model:gemini-3.5-flash-lite |
