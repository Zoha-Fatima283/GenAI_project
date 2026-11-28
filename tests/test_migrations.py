import os
import subprocess
import sys

from sqlalchemy import create_engine, inspect

from securespec.service import db


def alembic(url, *args):
    return subprocess.run([sys.executable, "-m", "alembic", *args], env={**os.environ, "DATABASE_URL": url},
                          capture_output=True, text=True, check=False)


def test_baseline_migration_creates_exactly_the_models_tables_and_downgrades_cleanly(tmp_path):
    url = f"sqlite:///{tmp_path / 'm.db'}"
    up = alembic(url, "upgrade", "head")
    assert up.returncode == 0, up.stderr
    insp = inspect(create_engine(url))
    for table in db.Base.metadata.sorted_tables:
        assert table.name in insp.get_table_names(), table.name
        assert {c["name"] for c in insp.get_columns(table.name)} == {c.name for c in table.columns}, table.name
    down = alembic(url, "downgrade", "base")
    assert down.returncode == 0, down.stderr
    assert set(inspect(create_engine(url)).get_table_names()) <= {"alembic_version"}


def test_no_pending_model_changes(tmp_path):
    """If this fails, a model changed without a migration: run `alembic revision --autogenerate`."""
    url = f"sqlite:///{tmp_path / 'm.db'}"
    assert alembic(url, "upgrade", "head").returncode == 0
    chk = alembic(url, "check")
    assert chk.returncode == 0, chk.stdout + chk.stderr
