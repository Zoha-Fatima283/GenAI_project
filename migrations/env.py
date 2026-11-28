import os

from alembic import context
from sqlalchemy import create_engine

from securespec.service import db

target_metadata = db.Base.metadata


def url() -> str:
    u = os.environ.get("DATABASE_URL")
    if not u:
        raise RuntimeError("set DATABASE_URL (for example postgresql+psycopg://user:pass@host/db)")
    return u


def run_migrations_online() -> None:
    engine = create_engine(url())
    with engine.connect() as conn:
        context.configure(connection=conn, target_metadata=target_metadata, compare_type=True, render_as_batch=url().startswith("sqlite"))
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    context.configure(url=url(), target_metadata=target_metadata, literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()
else:
    run_migrations_online()
