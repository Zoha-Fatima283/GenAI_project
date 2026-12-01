# Runbook

## Laptop (development)
```powershell
copy .env.example .env          # set GEMINI_API_KEY (paid tier for anything beyond your own code); never paste it in chat
docker compose up --build       # db, redis, api (8000), worker, ui (8501), all bound to 127.0.0.1
```
Open http://127.0.0.1:8501. Without Docker: `pip install -r requirements-dev.txt`, `python -m pytest -q` (no key needed).

## First live checks (nothing here has been run yet)
```powershell
python -m scripts.check_env                                      # which settings are missing (never prints values)
python -m scripts.check_gemini                                   # does the key work, which models exist
python -m scripts.eval_verification --split dev --system B1      # Semgrep only: free
python -m scripts.eval_verification --split dev --system S --limit 4 --write docs/results_verification_dev.md
```
Expect to adjust prompts. Check the printed cost against `PRICE_IN_PER_M/PRICE_OUT_PER_M` (they are estimates).

## Production (single VM with Docker)
1. DNS A record for your domain to the VM; ports 80/443 open. 2. On the VM: clone the repo; create `.env` with
`ENVIRONMENT=production SERVICE_API_KEY=<random> GEMINI_API_KEY AUTO_CREATE_TABLES=false POSTGRES_PASSWORD=<random> DOMAIN PUBLIC_URL=https://<domain> TRUST_PROXY_HEADERS=true`
(and, for webhooks, `GITHUB_WEBHOOK_SECRET`, `GITHUB_ALLOWED_REPOS`, GitHub App settings). 3.
`docker compose -f docker-compose.yml -f compose.prod.yml up -d --build` then
`docker compose -f docker-compose.yml -f compose.prod.yml exec api alembic upgrade head`. 4. Repository secrets for CD:
`DEPLOY_HOST DEPLOY_USER DEPLOY_SSH_KEY DEPLOY_PATH`. The API refuses to start in production without the keys.

Only the proxy is public. The API accepts the GitHub webhook through the proxy and otherwise is reachable only by the UI.

## Evaluation systems
`scripts.eval_verification --system` takes S (full tool), B1 (Semgrep only), B2 (plain LLM), B3 (Semgrep + LLM, no agent loop),
A1 (no repository retrieval), A2 (no validator or verifier), A3 (forced binary, no Insufficient Evidence). `--answerable-only` skips the
8 incomplete items; `--model` and `--verifier-model` compare models. Failed API calls are counted and listed, never hidden.

## Email alerts (X1)
Set `ALERT_EMAIL_TO`, `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` (and `ALERT_EMAIL_FROM`). One plain-text email per finished run that has
a High or Critical violation; it contains ids, locations and a link, never code. A send failure is an `alert_failed` event.

## Cost control
Per run `RUN_COST_CAP_USD` (remaining requirements become Insufficient Evidence, flag `budget:cost_cap`); per day `DAILY_COST_CAP_USD`
(new verifications get HTTP 429). Spend is an estimate from token counts. Use a paid-tier key: on a free tier Google may use prompts to improve products.

## Incidents
- **Everything Insufficient, note "static analysis did not run":** Semgrep missing or crashing; check `SEMGREP_BIN`, worker logs.
- **Everything Insufficient, flags `agent:model_error`:** key, quota or model name; run `scripts.check_gemini`.
- **Key exposed:** revoke it in AI Studio, create a new one, update `.env`, `docker compose up -d`. History keeps old keys: rotate, do not just delete.
- **Stuck run:** `GET /runs/{id}/events`; the verification deadline is `RUN_TIMEOUT_S`.
- **Delete a user's data:** `DELETE /runs/{id}` (pasted code is already removed when a run ends).
- **Containers up but requests fail:** `GET /health` says the process is alive; `GET /ready` also needs the database. A 503 from `/ready` means the database is unreachable (the response never shows why; read the API log).
