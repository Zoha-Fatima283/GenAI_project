# Deployment status (2026-12-03)

**Result: NOT deployed. There is no public URL and none is claimed.**

## Why

A public deployment needs a virtual machine, a domain with a DNS A record and open ports 80/443. None of these exists: they have to be created by the project owner with their own accounts, and the assistant working on this repository has no access to a cloud provider or a domain registrar. Nothing was attempted and failed; it was not attempted.

## What was checked locally (no VM involved)

| Check | Result |
|---|---|
| `docker compose -f docker-compose.yml -f compose.prod.yml config` without `POSTGRES_PASSWORD` and `DOMAIN` | refuses to render ("required variable ... is missing"), as intended |
| Same command with dummy values | renders; services `db redis api ui proxy worker`; only the proxy publishes ports 80 and 443 |
| Interactive docs in production | `docs_url`, `redoc_url`, `openapi_url` are `None` when `ENVIRONMENT=production` (`securespec/service/api.py`); `tests/test_openapi.py::test_interactive_docs_are_served_in_development_only` and `tests/test_hardening.py::test_production_refuses_to_start_unsafe` pass |
| API refuses to start in production without the keys | covered by `tests/test_hardening.py` (offline) |
| Secrets in the repository | scanned 2026-12-02: no API key, token or PEM header in any commit; `.env` was never committed; the live key from `.env` appears in no commit. The only pattern hits are fake strings in the log-redaction tests. `labels_a.json` (AI labeller sheet, not a secret) is now untracked and ignored; it remains in older history. |

## What was NOT done

- No `docker compose -f ... up` of the production stack, no TLS certificate issued, no real request through the proxy, no run of the `deploy.yml` workflow (repository secrets `DEPLOY_HOST DEPLOY_USER DEPLOY_SSH_KEY DEPLOY_PATH` are not set).
- No load, backup or restore test.

## What the owner must do

Follow "Production" in `docs/runbook.md`: VM, DNS record, `.env` with `ENVIRONMENT=production`, `SERVICE_API_KEY`, `POSTGRES_PASSWORD`, `DOMAIN`, `PUBLIC_URL`, `AUTO_CREATE_TABLES=false`, a billing-enabled Gemini key, then `docker compose -f docker-compose.yml -f compose.prod.yml up -d --build` and `... exec api alembic upgrade head`. Expect alembic to fail on a database that was created by `create_all` (see `database_verification.md`). Record the real URL here only after a request through it works.
