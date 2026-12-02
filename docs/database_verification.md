# Database verification (task 6) — 2026-12-01

**Result: `alembic upgrade head` works on a real PostgreSQL server.** Recorded honestly, with what this does *not* prove.

| Check | Command | Result |
|---|---|---|
| Upgrade to head on an empty database | `alembic upgrade head` | OK, revision `0002 (head)`; tables `runs`, `run_events`, `finding_feedback`, `alembic_version` created |
| Full downgrade | `alembic downgrade base` | OK (only `alembic_version` left) |
| Upgrade again | `alembic upgrade head` | OK |
| Models vs migrations drift | `alembic check` | "No new upgrade operations detected." |
| Row-lock test, normally skipped | `TEST_DATABASE_URL=… pytest tests/test_service.py::test_two_simultaneous_confirms_have_exactly_one_winner` | passed (with `tests/test_migrations.py`, `tests/test_service_worker.py`: 58 passed, 0 skipped) |

## What was used

PostgreSQL **16.15** from the Ubuntu package, started with `initdb`/`pg_ctl` on port 5433 in a Linux sandbox, with a role `shipit` and a database `shipit` (and `shipit_test`). `DATABASE_URL=postgresql+psycopg://shipit:…@localhost:5433/shipit`. The password is a throwaway for this sandbox and is not in the repository.

## What this does not show

- It was **not run through `docker compose`** and not on the `pgvector` image the compose file uses (`docker/initdb/01-extensions.sql`). The migrations do not use pgvector, so this should not matter, but it is not verified on that image. Run `docker compose up -d db` and `docker compose run --rm api alembic upgrade head` on your machine to close the gap.
- Not tested on Windows, not tested against a database that already holds data from `create_all` (the upgrade path for an existing deployment).
- No load or backup/restore test.

## Second verification on the compose database (2026-12-02, Windows, Docker Desktop)

Image `pgvector/pgvector:pg16` from `docker-compose.yml` (PostgreSQL 16.16, extensions `plpgsql` and `vector`), started with `docker compose up -d db`; alembic ran from the project venv on Windows against `localhost:5432` (not through the `api` container).

| Check | Result |
|---|---|
| `alembic upgrade head` on a **new empty database** (`shipit_verify` on that server) | OK; revision `0002 (head)`; tables `alembic_version, finding_feedback, run_events, runs` |
| `alembic downgrade base` | OK; only `alembic_version` left |
| `alembic upgrade head` again | OK; `0002 (head)`, same four tables |
| `alembic check` | "No new upgrade operations detected." |
| `alembic upgrade head` on the **existing `securespec` database of the compose volume** | **FAILED**: `DuplicateTable: relation "runs" already exists` |

The failure is the case the first verification listed as untested: the compose volume had been created earlier by the application's `create_all` (3 tables, 3 stored runs, no `alembic_version`), so the migration cannot create tables that exist. Nothing was changed in that database (checked afterwards: same 3 tables, 3 runs). An existing deployment that was created by `create_all` must be brought under alembic with `alembic stamp 0002` after checking that its schema matches, or be recreated. This is not automated and was not tested. Production uses `AUTO_CREATE_TABLES=false`, so a fresh production database goes through the migrations.

Not done: the same commands inside the `api` container (`docker compose run --rm api alembic upgrade head`), a restore of data after the downgrade/upgrade, and the row-lock test on this server. The scratch database was dropped afterwards.

## Reproduce

```powershell
docker compose up -d db
$env:DATABASE_URL = "postgresql+psycopg://shipit:<password>@localhost:5432/shipit"
alembic upgrade head
alembic check
$env:TEST_DATABASE_URL = $env:DATABASE_URL   # use a scratch database
python -m pytest -q tests/test_service.py tests/test_migrations.py
```
