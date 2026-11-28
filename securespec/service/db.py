"""Persistence for runs and their audit events (SQLAlchemy 2.x; PostgreSQL in production, SQLite in tests).

Privacy (proposal section 7): pasted code is kept only while a run needs it and is removed when the run
ends; what stays is the findings, short evidence, the context record (locations, no source) and a hash."""
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint, create_engine, update
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column
from sqlalchemy.pool import StaticPool

JSONType = JSON().with_variant(JSONB(), "postgresql")

QUEUED, DERIVING, AWAITING, VERIFYING, DONE, FAILED = (
    "queued", "deriving", "awaiting_confirmation", "verifying", "done", "failed")
STATUSES = (QUEUED, DERIVING, AWAITING, VERIFYING, DONE, FAILED)


def utcnow() -> datetime:
    return datetime.now(UTC)


def iso(dt: datetime | None) -> str | None:
    if dt is None:
        return None
    if dt.tzinfo is None:                           # SQLite drops the zone; everything is stored as UTC
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).isoformat(timespec="seconds")


class Base(DeclarativeBase):
    pass


class Run(Base):
    __tablename__ = "runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    status: Mapped[str] = mapped_column(String(32), index=True)
    mode: Mapped[str] = mapped_column(String(16))                       # snippet | pull_request
    description: Mapped[str] = mapped_column(Text)
    target_level: Mapped[int] = mapped_column(Integer, default=1)
    pr_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    head_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    assumptions: Mapped[list] = mapped_column(JSONType, default=list)
    code: Mapped[str | None] = mapped_column(Text, nullable=True)    # snippet mode only; cleared when the run ends
    code_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    derivation: Mapped[dict | None] = mapped_column(JSONType, nullable=True)   # DerivationRun
    results: Mapped[list | None] = mapped_column(JSONType, nullable=True)      # [VerificationResult]
    context: Mapped[dict | None] = mapped_column(JSONType, nullable=True)      # ContextBundle (no source code)
    warnings: Mapped[list] = mapped_column(JSONType, default=list)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    post_review: Mapped[bool] = mapped_column(Boolean, default=False)    # post the result as a COMMENT review (pull_request mode)
    review_url: Mapped[str | None] = mapped_column(String(300), nullable=True)
    cost_usd: Mapped[float] = mapped_column(Float, default=0.0)          # model spend of the verification (estimate from token counts)
    llm_calls: Mapped[int] = mapped_column(Integer, default=0)
    verify_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RunEvent(Base):
    """Audit log: every step and developer decision of a run (proposal section 11)."""
    __tablename__ = "run_events"
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("runs.id"), index=True)
    time: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    kind: Mapped[str] = mapped_column(String(40))
    detail: Mapped[str] = mapped_column(Text, default="")


class FindingFeedback(Base):
    """The developer's verdict on one finding: the feedback loop of the dashboard (F7). One row per run + requirement."""
    __tablename__ = "finding_feedback"
    __table_args__ = (UniqueConstraint("run_id", "asvs_id", name="uq_feedback_run_req"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[str] = mapped_column(String(36), ForeignKey("runs.id"), index=True)
    asvs_id: Mapped[str] = mapped_column(String(40))
    verdict_shown: Mapped[str] = mapped_column(String(32))
    label: Mapped[str] = mapped_column(String(16))                       # useful | wrong | unclear
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


def make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        kw: dict = {"connect_args": {"check_same_thread": False}}
        if ":memory:" in url or url in ("sqlite://", "sqlite:///"):
            kw["poolclass"] = StaticPool
        return create_engine(url, **kw)
    return create_engine(url, pool_pre_ping=True)


def add_event(session: Session, run_id: str, kind: str, detail: str = "") -> None:
    session.add(RunEvent(run_id=run_id, kind=kind, detail=detail[:2000]))


def cas_status(session: Session, run_id: str, expected: Iterable[str], new: str, **fields) -> bool:
    """Atomic compare-and-set of the status. Celery may deliver a task twice; only one delivery wins."""
    res = session.execute(update(Run).where(Run.id == run_id, Run.status.in_(list(expected)))
                          .values(status=new, updated_at=utcnow(), **fields))
    return res.rowcount == 1
