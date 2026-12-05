# Deployment as one Hugging Face Space (Docker SDK)

**Status: written and statically checked, NOT built and NOT run on Hugging Face.** Nothing here has been verified on a live Space.

## What runs

One container, started by `deploy/space/start.sh`, supervised by `deploy/space/supervisord.conf`:

| process | listens on | role |
|---|---|---|
| nginx | `0.0.0.0:7860` (the only public port) | `/health` and `/webhooks/github` go to the API, everything else to the interface (websocket upgrade included) |
| Streamlit UI | `127.0.0.1:8501` | the interface; calls the API with `SERVICE_API_KEY` |
| API (uvicorn) | `127.0.0.1:8000` | FastAPI service, `ENVIRONMENT=production` (docs and OpenAPI pages are off) |
| Celery worker | none | derivation and verification jobs, concurrency 2 |
| Redis | `127.0.0.1:6379` | Celery broker, no persistence |

The old `Dockerfile` (API and worker for compose) is now `Dockerfile.api`, because a Space needs a file named `Dockerfile` in the repo root. `docker-compose.yml` and CI were updated to match.

## Database: SQLite (chosen), not PostgreSQL

The code supports SQLite: `make_engine` has a SQLite branch, the JSON columns are a generic `JSON` with a PostgreSQL `JSONB` variant, the alembic env switches to batch mode for SQLite, and CI already runs `alembic upgrade head && alembic check` on SQLite. Chosen because one file needs no extra daemon, no password and no second persistent volume in a one-container Space. Costs: one writer at a time (fine for a demo with `--concurrency 2`); without persistent storage the file lives in the container and **all runs are lost on every restart** (a Space also restarts after it sleeps). With persistent storage enabled the database is kept in `/data/shipit.db`. The row-lock test for two simultaneous confirmations is a PostgreSQL test and was not run against SQLite; the status change itself is an atomic compare-and-set in SQL.

## Secrets and settings (environment variables only)

Set in the Space under *Settings, Variables and secrets*. Nothing is baked into the image; `.env` is not copied (`.dockerignore`). The container refuses to start if a required secret is missing.

| name | required | note |
|---|---|---|
| `GEMINI_API_KEY` | yes | secret. A billing-enabled key keeps prompts out of Google's product-improvement data |
| `SERVICE_API_KEY` | yes | secret. The API requires it; the interface uses it internally |
| `DATABASE_URL` | no | default `sqlite:////home/user/app/data/shipit.db` or `/data/shipit.db` when persistent storage exists |
| `RUN_COST_CAP_USD`, `DAILY_COST_CAP_USD` | no | defaults 0.5 and 2.0 (the application defaults are 1.0 and 10.0) |
| `LLM_MODEL`, `VERIFY_MODEL`, `VERIFIER_MODEL` | no | model names; see `securespec/config.py` |
| `GITHUB_WEBHOOK_SECRET`, `GITHUB_ALLOWED_REPOS`, `GITHUB_APP_ID`, `GITHUB_PRIVATE_KEY_PATH`, `GITHUB_INSTALLATION_ID` | no | only for the GitHub App; a private key would need a secret file, which a Space cannot mount, so use a fine-grained `GITHUB_TOKEN` secret instead |

## Build and run locally (needs Docker)

```powershell
docker build -t shipit-space .
docker run --rm -p 7860:7860 -e GEMINI_API_KEY=<your key> -e SERVICE_API_KEY=<random string> shipit-space
```

Then open http://127.0.0.1:7860 and check http://127.0.0.1:7860/health (`{"status":"ok"}`). The first build downloads PyTorch (CPU), Semgrep and the embedding model and takes a long time. Passing a key with `-e` puts it in your shell history: for anything but a throwaway key use `--env-file` with a file outside the repository.

## Deploy to a Space

1. Create a Space with SDK **Docker**; the `README.md` header already sets `sdk: docker` and `app_port: 7860`.
2. Add the two secrets above.
3. `git remote add space https://huggingface.co/spaces/<user>/<space>` and push this branch to the Space's `main`.
4. Watch the build log; the Space turns green when `/health` answers.

## Limits and untested points

- A public Space URL lets anyone use the interface and spend your Gemini quota: set the Space to **private**, or keep the low cost caps and accept the risk.
- Free CPU Spaces sleep when idle and have limited memory; PyTorch, the embedding model and Semgrep make this a heavy image.
- The rate limiter uses the last `X-Forwarded-For` entry; that this is the real client behind Hugging Face's edge proxy is an assumption.
- Streamlit inside the Space's iframe, the websocket through nginx, the `HEALTHCHECK` and the GitHub webhook through the Space URL are untested.
- Branch `feature/hf-space-deploy` starts from `dev`; the later fixes on `feature/final-stretch` (webhook posts its review, `GITHUB_INSTALLATION_ID`, decision v2 switch) are not in it until merged.
