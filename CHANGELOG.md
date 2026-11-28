# Changelog

## Unreleased (feature/verification-and-app)
### Added
- Verification engine: evidence validator, Table 8 decision rules, job-layer invariants.
- Semgrep runner with 19 original ASVS-mapped rules and fixtures (adds deserialization, XML entities, TLS verification, redirects, debug mode).
- Agent with bounded read-only tools, independent verifier and per-run cost cap.
- Report endpoint, safe Markdown rendering, PR review comments, GitHub webhook.
- Streamlit UI with feedback buttons and dashboard.
- Alembic migrations, request limits, rate limiting, log redaction, daily cost cap.
- CI/CD workflows, production compose file with TLS proxy.

- `GET /ready` (database check), request-id middleware, `scripts.check_env`, `scripts/dev.ps1`.
- Adversarial tests for evidence validation and webhook/API-key headers.

- Mint dashboard theme for the UI: pill navigation, pastel stat cards, verdict donut, activity chart, coloured report cards (`securespec/ui/theme.py`, `.streamlit/config.toml`).

### Fixed
- `streamlit run securespec/ui/app.py` crashed with ModuleNotFoundError outside pytest.
- A non-ASCII `X-Hub-Signature-256` header returned 500; it is now a 401.
- `.coverage` was tracked in git.
- Line numbers after form feed and U+2028.
- Hostile nesting returned 500 instead of 422.
- Names imported from missing repository modules now block Satisfied.
- Gemini output-token usage was read from the wrong field.
