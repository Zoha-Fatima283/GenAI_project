"""HTTP API (F1, plus the confirm step of F3).

Flow:  POST /runs  ->  derive (background)  ->  GET /runs/{id}  (awaiting_confirmation)
       POST /runs/{id}/edit  (promote | demote | remove, optional, logged)
       POST /runs/{id}/confirm  ->  verify (background)  ->  GET /runs/{id}  (done)
Only confirmed requirements are verified. Nothing here changes code or talks to GitHub.
"""
import ast
import hashlib
import hmac
import uuid
from contextlib import asynccontextmanager
from typing import List, Literal, Optional

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Response
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from securespec.github_client import parse_pr_url
from securespec.limits import MAX_BYTES
from securespec.pipeline import DerivationRun
from securespec.review import confirm, confirmed_requirements, demote, promote, remove
from securespec.schemas import RunInput, VerificationResult
from securespec.service import db
from securespec.service.jobs import Dispatcher
from securespec.service.settings import ServiceSettings

MAX_SNIPPET_LINES = 200                 # Table 14, snippet mode
MAX_ASSUMPTIONS = 10
MAX_ASSUMPTION_CHARS = 500


class CreateRunRequest(RunInput):
    """RunInput (the shared schema) with the checks of the input stage."""
    feature_description: str = Field(min_length=10, max_length=5000)
    target_level: int = Field(default=1, ge=1, le=3)

    @model_validator(mode="after")
    def _check(self):
        if bool(self.code) == bool(self.pr_url):
            raise ValueError("provide exactly one of 'code' (a pasted Python file) or 'pr_url' (a GitHub pull request)")
        if len(self.assumptions) > MAX_ASSUMPTIONS or any(len(a) > MAX_ASSUMPTION_CHARS for a in self.assumptions):
            raise ValueError(f"at most {MAX_ASSUMPTIONS} assumptions of {MAX_ASSUMPTION_CHARS} characters each")
        if self.pr_url:
            owner, repo, number = parse_pr_url(self.pr_url)               # raises ValueError with a clear message
            self.pr_url = f"https://github.com/{owner}/{repo}/pull/{number}"
        else:
            if len(self.code.encode("utf-8")) > MAX_BYTES:
                raise ValueError(f"the code is larger than {MAX_BYTES // 1024} KB; submit a pull request URL instead")
            if self.code.count("\n") + 1 > MAX_SNIPPET_LINES:
                raise ValueError(f"snippet mode accepts one file of at most {MAX_SNIPPET_LINES} lines; "
                                 "submit a pull request URL for larger changes")
            try:
                ast.parse(self.code)
            except (SyntaxError, ValueError) as e:
                raise ValueError(f"the code is not valid Python ({getattr(e, 'msg', e)} at line {getattr(e, 'lineno', '?')})")
        return self


class EditRequest(BaseModel):
    action: Literal["promote", "demote", "remove"]
    asvs_id: str = Field(min_length=3, max_length=40)


class ConfirmRequest(BaseModel):
    asvs_ids: Optional[List[str]] = Field(default=None, max_length=50)    # default: every Mandatory requirement


class CreatedRun(BaseModel):
    id: str
    status: str


class RunView(BaseModel):
    id: str
    status: str
    mode: str
    description: str
    target_level: int
    pr_url: Optional[str] = None
    head_sha: Optional[str] = None
    assumptions: List[str] = []
    created_at: str
    updated_at: str
    derivation: Optional[dict] = None
    results: Optional[List[VerificationResult]] = None
    context: Optional[dict] = None
    warnings: List[str] = []
    error: Optional[str] = None


class EventView(BaseModel):
    time: str
    kind: str
    detail: str


def view(run: db.Run) -> RunView:
    return RunView(
        id=run.id, status=run.status, mode=run.mode, description=run.description, target_level=run.target_level,
        pr_url=run.pr_url, head_sha=run.head_sha, assumptions=list(run.assumptions or []),
        created_at=db.iso(run.created_at), updated_at=db.iso(run.updated_at), derivation=run.derivation,
        results=[VerificationResult.model_validate(r) for r in run.results] if run.results is not None else None,
        context=run.context, warnings=list(run.warnings or []), error=run.error)               # never includes the code


def create_app(settings: ServiceSettings, engine: Engine, dispatcher: Dispatcher) -> FastAPI:
    session_factory = sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(_app):
        db.Base.metadata.create_all(engine)              # alembic migrations come with the Assignment 4 hardening
        yield

    app = FastAPI(title="Ship It?", version="0.1", lifespan=lifespan)
    key = settings.service_api_key.get_secret_value()

    def get_session():
        with session_factory() as s:
            yield s

    def require_key(x_api_key: Optional[str] = Header(default=None)):
        if key and not (x_api_key and hmac.compare_digest(x_api_key.encode(), key.encode())):
            raise HTTPException(401, "missing or invalid API key")

    router = APIRouter(prefix="/runs", dependencies=[Depends(require_key)])

    def locked(s: Session, run_id: str) -> db.Run:
        run = s.execute(select(db.Run).where(db.Run.id == run_id).with_for_update()).scalar_one_or_none()
        if run is None:
            raise HTTPException(404, "run not found")
        return run

    def derivation_of(run: db.Run) -> DerivationRun:
        if run.status != db.AWAITING or run.derivation is None:
            raise HTTPException(409, f"the requirement list can only be changed while the run is "
                                     f"'{db.AWAITING}' (this run is '{run.status}')")
        return DerivationRun.model_validate(run.derivation)

    def dispatch(fn, run_id: str, s: Session) -> None:
        try:
            fn(run_id)
        except Exception:                                # broker down, etc.
            s.rollback()
            with session_factory() as s2:
                if db.cas_status(s2, run_id, [db.QUEUED, db.VERIFYING], db.FAILED,
                                 error="the job queue is unavailable; try again later", code=None):
                    db.add_event(s2, run_id, "failed", "job queue unavailable")
                s2.commit()
            raise HTTPException(503, "the job queue is unavailable; try again later")

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @router.post("", status_code=202, response_model=CreatedRun)
    def create_run(req: CreateRunRequest, s: Session = Depends(get_session)):
        run_id = str(uuid.uuid4())
        s.add(db.Run(id=run_id, status=db.QUEUED, mode="snippet" if req.code else "pull_request",
                     description=req.feature_description.strip(), target_level=req.target_level, pr_url=req.pr_url,
                     assumptions=list(req.assumptions), code=req.code,
                     code_hash=hashlib.sha256(req.code.encode("utf-8")).hexdigest() if req.code else None,
                     warnings=[]))
        db.add_event(s, run_id, "created", "snippet" if req.code else "pull request")
        s.commit()
        dispatch(dispatcher.derive, run_id, s)
        return CreatedRun(id=run_id, status=db.QUEUED)

    @router.get("/{run_id}", response_model=RunView)
    def get_run(run_id: str, s: Session = Depends(get_session)):
        run = s.get(db.Run, run_id)
        if run is None:
            raise HTTPException(404, "run not found")
        return view(run)

    @router.get("/{run_id}/events", response_model=List[EventView])
    def get_events(run_id: str, s: Session = Depends(get_session)):
        if s.get(db.Run, run_id) is None:
            raise HTTPException(404, "run not found")
        rows = s.execute(select(db.RunEvent).where(db.RunEvent.run_id == run_id).order_by(db.RunEvent.id)).scalars()
        return [EventView(time=db.iso(e.time), kind=e.kind, detail=e.detail) for e in rows]

    @router.post("/{run_id}/edit", response_model=RunView)
    def edit_requirements(run_id: str, req: EditRequest, s: Session = Depends(get_session)):
        run = locked(s, run_id)
        dr = derivation_of(run)
        try:
            {"promote": promote, "demote": demote, "remove": remove}[req.action](dr, req.asvs_id)
        except KeyError:
            raise HTTPException(404, f"{req.asvs_id} is not in the list")
        except ValueError as e:
            raise HTTPException(422, str(e))
        run.derivation = dr.model_dump(mode="json")          # a new object, so the change is persisted
        run.updated_at = db.utcnow()
        db.add_event(s, run_id, "edit", f"{req.action} {req.asvs_id}")
        s.commit()
        return view(run)

    @router.post("/{run_id}/confirm", status_code=202, response_model=RunView)
    def confirm_requirements(run_id: str, req: ConfirmRequest = ConfirmRequest(), s: Session = Depends(get_session)):
        run = locked(s, run_id)
        dr = derivation_of(run)
        try:
            confirm(dr, req.asvs_ids)
        except KeyError as e:
            raise HTTPException(404, f"{e.args[0]}")
        except ValueError as e:
            raise HTTPException(422, str(e))
        chosen = confirmed_requirements(dr)
        if not chosen:
            raise HTTPException(422, "no requirement is confirmed; there is nothing to verify")
        run.derivation = dr.model_dump(mode="json")
        if not db.cas_status(s, run_id, [db.AWAITING], db.VERIFYING):
            raise HTTPException(409, "the run is no longer waiting for confirmation")
        db.add_event(s, run_id, "confirmed", ", ".join(d.requirement.asvs_id for d in chosen))
        s.commit()
        dispatch(dispatcher.verify, run_id, s)
        s.refresh(run)
        return view(run)

    @router.delete("/{run_id}", status_code=204)
    def delete_run(run_id: str, s: Session = Depends(get_session)):
        run = locked(s, run_id)
        if run.status in (db.DERIVING, db.VERIFYING):
            raise HTTPException(409, "the run is being processed; delete it when it has finished")
        s.execute(delete(db.RunEvent).where(db.RunEvent.run_id == run_id))
        s.delete(run)
        s.commit()
        return Response(status_code=204)

    app.include_router(router)
    return app
