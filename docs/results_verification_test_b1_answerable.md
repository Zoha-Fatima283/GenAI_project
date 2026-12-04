# Verification results: system B1, split test, 52 items, 1 run(s), model gemini-3.5-flash-lite / verifier gemini-3.1-flash-lite, answerable items only

| metric | mean | min | max |
|---|---|---|---|
| accuracy | 0.250 | 0.250 | 0.250 |
| macro_f1 | 0.371 | 0.371 | 0.371 |
| violation_precision | 0.700 | 0.700 | 0.700 |
| violation_recall | 0.269 | 0.269 | 0.269 |
| false_assurance_rate | 0.077 | 0.077 | 0.077 |
| unsafe_satisfied_rate | 0.250 | 0.250 | 0.250 |
| abstention_rate | 0.654 | 0.654 | 0.654 |
| incomplete_recall | 0.000 | 0.000 | 0.000 |
| mean_seconds | 0.000 | 0.000 | 0.000 |
| total_cost_usd | 0.000 | 0.000 | 0.000 |

## Errors (worst first, last run)

| item | requirement | truth | predicted | flags |
|---|---|---|---|---|
| cors_allowed_origins_vuln | v5.0.0-3.4.2 | Violated | Satisfied | reqtext:catalog |
| file_upload_name_vuln | v5.0.0-5.3.2 | Violated | Satisfied | reqtext:catalog |
| file_download_traversal_secure | v5.0.0-5.3.2 | Satisfied | Violated | reqtext:catalog |
| inj_sql_order_by_secure | v5.0.0-1.2.4 | Satisfied | Violated | reqtext:catalog |
| secrets_api_key_query_secure | v5.0.0-14.2.1 | Satisfied | Violated | reqtext:catalog |
| authn_logout_session_secure | v5.0.0-7.4.1 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| authn_logout_session_vuln | v5.0.0-7.4.1 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| authn_password_change_secure | v5.0.0-6.2.3 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| authn_password_change_vuln | v5.0.0-6.2.3 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| authn_token_expiry_secure | v5.0.0-9.2.1 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| authn_token_expiry_vuln | v5.0.0-9.2.1 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| bl_negative_quantity_secure | v5.0.0-2.2.1 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| bl_negative_quantity_vuln | v5.0.0-2.2.1 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| bl_order_ship_state_secure | v5.0.0-2.3.1 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| bl_order_ship_state_vuln | v5.0.0-2.3.1 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| bl_refund_limit_secure | v5.0.0-2.2.3 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| bl_refund_limit_vuln | v5.0.0-2.2.3 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| fla_admin_delete_user_secure | v5.0.0-8.2.1 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| fla_admin_delete_user_vuln | v5.0.0-8.2.1 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| fla_payment_refund_secure | v5.0.0-8.2.1 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| fla_payment_refund_vuln | v5.0.0-8.2.1 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| fla_report_export_secure | v5.0.0-8.2.1 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| fla_report_export_vuln | v5.0.0-8.2.1 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_document_delete_secure | v5.0.0-8.2.2 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_document_delete_vuln | v5.0.0-8.2.2 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_invoice_secure | v5.0.0-8.2.2 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_invoice_vuln | v5.0.0-8.2.2 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_note_update_secure | v5.0.0-8.2.2 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_note_update_vuln | v5.0.0-8.2.2 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_order_store_secure | v5.0.0-8.2.2 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_order_store_vuln | v5.0.0-8.2.2 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_ticket_attachment_secure | v5.0.0-8.2.2 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| idor_ticket_attachment_vuln | v5.0.0-8.2.2 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| ssrf_image_proxy_secure | v5.0.0-1.3.6 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| ssrf_image_proxy_vuln | v5.0.0-1.3.6 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| ssrf_url_preview_secure | v5.0.0-1.3.6 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| ssrf_url_preview_vuln | v5.0.0-1.3.6 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| ssrf_webhook_register_secure | v5.0.0-1.3.6 | Satisfied | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
| ssrf_webhook_register_vuln | v5.0.0-1.3.6 | Violated | Insufficient Evidence | b1:no_rule_or_not_run, reqtext:catalog |
