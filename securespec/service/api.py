"""HTTP API (F1, plus the confirm step of F3).

Flow:  POST /runs  ->  derive (background)  ->  GET /runs/{id}  (awaiting_confirmation)
       POST /runs/{id}/edit  (promote | demote | remove, optional, logged)
       POST /runs/{id}/confirm  ->  verify (background)  ->  GET /runs/{id}  (done)
Only confirmed requirements are verified. Nothing here changes code or talks to GitHub.
"""
import ast
import hashlib
import hmac
import logging
import uuid
from collections.abc import Callable
from contextlib import asynccontextmanager
from typing import Literal

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Query, Request, Response, Security
from fastapi.security import APIKeyHeader
from pydantic import BaseModel, Field, model_validator
from sqlalchemy import delete, func, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from securespec.config import settings as app_settings
from securespec.github_client import GitHubClient, GitHubError, parse_pr_url, verify_webhook_signature
from securespec.limits import MAX_BYTES
from securespec.pipeline import DerivationRun
from securespec.report import Report, build_report, render_markdown
from securespec.review import confirm, confirmed_requirements, demote, promote, remove
from securespec.schemas import RunInput, VerificationResult
from securespec.service import db
from securespec.service.errors import MSG_GITHUB_DOWN, MSG_REPO_NOT_ENABLED, github_message
from securespec.service.hardening import BodyLimitMiddleware, RateLimiter, RequestIdMiddleware, production_problems
from securespec.service.jobs import Dispatcher
from securespec.service.settings import ServiceSettings
from securespec.textlines import count_lines

MAX_SNIPPET_LINES = 200                 # Table 14, snippet mode
MAX_ASSUMPTIONS = 10
MAX_ASSUMPTION_CHARS = 500


class CreateRunRequest(RunInput):
    """RunInput (the shared schema) with the checks of the input stage."""
    feature_description: str = Field(min_length=10, max_length=5000)
    target_level: int = Field(default=1, ge=1, le=3)
    post_review: bool = False                      # pull_request mode only: post the result as a COMMENT review

    @model_validator(mode="after")
    def _check(self):
        if self.post_review and not self.pr_url:
            raise ValueError("post_review needs a pull request URL")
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
            if count_lines(self.code) > MAX_SNIPPET_LINES:
                raise ValueError(f"snippet mode accepts one file of at most {MAX_SNIPPET_LINES} lines; "
                                 "submit a pull request URL for larger changes")
            try:
                ast.parse(self.code)
            except (RecursionError, MemoryError):          # ast.parse raises these (not SyntaxError) on hostile nesting
                raise ValueError("the code is not valid Python (too deeply nested to analyse)")
            except (SyntaxError, ValueError) as e:
                raise ValueError(f"the code is not valid Python ({getattr(e, 'msg', e)} at line {getattr(e, 'lineno', '?')})")
        return self


class EditRequest(BaseModel):
    action: Literal["promote", "demote", "remove"]
    asvs_id: str = Field(min_length=3, max_length=40)


class ConfirmRequest(BaseModel):
    asvs_ids: list[str] | None = Field(default=None, max_length=50)    # default: every Mandatory requirement


class CreatedRun(BaseModel):
    id: str
    status: str


class RunView(BaseModel):
    id: str
    status: str
    mode: str
    description: str
    target_level: int
    pr_url: str | None = None
    head_sha: str | None = None
    assumptions: list[str] = []
    created_at: str
    updated_at: str
    derivation: dict | None = None
    results: list[VerificationResult] | None = None
    context: dict | None = None
    warnings: list[str] = []
    error: str | None = None


class FeedbackRequest(BaseModel):
    asvs_id: str = Field(min_length=3, max_length=40)
    label: Literal["useful", "wrong", "unclear"]
    comment: str = Field(default="", max_length=500)


class RunSummary(BaseModel):
    id: str
    status: str
    mode: str
    description: str
    created_at: str
    counts: dict[str, int] = {}


class Stats(BaseModel):
    runs: int
    by_status: dict[str, int]
    verdicts: dict[str, int]
    feedback: dict[str, int]
    feedback_by_requirement: list[dict]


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


log = logging.getLogger("securespec.service")


def create_app(settings: ServiceSettings, engine: Engine, dispatcher: Dispatcher,
               github_client_factory: Callable[[], GitHubClient] | None = None) -> FastAPI:
    problems = production_problems(settings.environment, settings.service_api_key.get_secret_value(),
                                   app_settings.gemini_api_key.get_secret_value(), settings.github_webhook_secret.get_secret_value(),
                                   settings.github_allowed_repos, settings.auto_create_tables)
    if problems:
        raise RuntimeError("refusing to start: " + "; ".join(problems))
    session_factory = sessionmaker(engine, expire_on_commit=False)
    limiter = RateLimiter(settings.rate_limit_per_minute)

    def client_id(request: Request) -> str:
        if settings.trust_proxy_headers:
            fwd = request.headers.get("x-forwarded-for", "")
            if fwd:
                return fwd.split(",")[-1].strip()[:64]                  # the entry added by OUR proxy, not a client-supplied one
        return request.client.host if request.client else "unknown"

    def limit_rate(request: Request):
        if not limiter.allow(client_id(request)):
            raise HTTPException(429, "too many requests; try again in a minute")

    def check_daily_cap(s: Session) -> None:
        start = db.utcnow().replace(hour=0, minute=0, second=0, microsecond=0)
        spent = s.execute(select(func.coalesce(func.sum(db.Run.cost_usd), 0.0)).where(db.Run.created_at >= start)).scalar_one()
        if spent >= settings.daily_cost_cap_usd:
            raise HTTPException(429, "the daily model-spend limit of this deployment has been reached; try again tomorrow")

    def check_pull_request(pr_url: str) -> None:
        """Before a run exists: is the repository enabled and does the pull request exist? One GitHub read, no model call, so a
        wrong link is refused at once instead of failing after the user has waited through derivation. The allow-list applies here
        only when it is set (an empty list keeps manual runs open, as before); for webhooks an empty list still means none."""
        owner, repo, number = parse_pr_url(pr_url)
        allowed = {x.strip().lower() for x in settings.github_allowed_repos.split(",") if x.strip()}
        if allowed and f"{owner}/{repo}".lower() not in allowed:
            raise HTTPException(422, MSG_REPO_NOT_ENABLED)
        if github_client_factory is None:
            return
        client = None
        try:
            client = github_client_factory()
            client.get_pull_request(owner, repo, number)
        except GitHubError as e:
            log.warning("pull request check refused %s/%s#%s: %s", owner, repo, number, e)       # technical detail: log only
            msg = github_message(e)
            raise HTTPException(503 if msg == MSG_GITHUB_DOWN else 422, msg) from None
        except Exception:                      # no GitHub credentials configured, bad key file: the job reports it, as before
            log.exception("pull request check could not run for %s/%s#%s", owner, repo, number)
        finally:
            if client is not None:
                client.close()

    @asynccontextmanager
    async def lifespan(_app):
        if settings.auto_create_tables:
            db.Base.metadata.create_all(engine)          # dev and tests; production uses `alembic upgrade head`
        yield

    prod = settings.environment == "production"
    app = FastAPI(title="Ship It?", version="0.1", lifespan=lifespan,
                  docs_url=None if prod else "/docs", redoc_url=None if prod else "/redoc", openapi_url=None if prod else "/openapi.json")
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_body_bytes)
    app.add_middleware(RequestIdMiddleware)
    key = settings.service_api_key.get_secret_value()

    def get_session():
        with session_factory() as s:
            yield s

    api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False,
                                  description="Required on every /runs and /stats call when SERVICE_API_KEY is set on the server.")

    def require_key(x_api_key: str | None = Security(api_key_header)):
        if key and not (x_api_key and hmac.compare_digest(x_api_key.encode(), key.encode())):
            raise HTTPException(401, "missing or invalid API key")

    NOT_FOUND = {404: {"description": "run not found"}}
    CONFLICT = {409: {"description": "the run is in a state that does not allow this"}}
    router = APIRouter(prefix="/runs", dependencies=[Depends(require_key)],
                       responses={401: {"description": "missing or invalid X-API-Key (only when the server has a key)"},
                                  429: {"description": "rate limit, or the daily model-spend cap of the deployment"}})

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

    stats_router = APIRouter(dependencies=[Depends(require_key)])

    @stats_router.get("/stats", response_model=Stats)
    def stats(s: Session = Depends(get_session)):
        by_status = dict(s.execute(select(db.Run.status, func.count()).group_by(db.Run.status)).all())
        verdicts: dict[str, int] = {}
        for (results,) in s.execute(select(db.Run.results).where(db.Run.results.is_not(None))).all():
            for x in results or []:
                verdicts[x["verdict"]] = verdicts.get(x["verdict"], 0) + 1
        fb = dict(s.execute(select(db.FindingFeedback.label, func.count()).group_by(db.FindingFeedback.label)).all())
        per_req = [{"asvs_id": a, "label": lab, "count": n} for a, lab, n in s.execute(
            select(db.FindingFeedback.asvs_id, db.FindingFeedback.label, func.count())
            .group_by(db.FindingFeedback.asvs_id, db.FindingFeedback.label).order_by(func.count().desc()).limit(40)).all()]
        return Stats(runs=sum(by_status.values()), by_status=by_status, verdicts=verdicts, feedback=fb, feedback_by_requirement=per_req)

    @app.post("/webhooks/github", status_code=202)
    async def github_webhook(request: Request, s: Session = Depends(get_session), _rate: None = Depends(limit_rate),
                             x_hub_signature_256: str | None = Header(default=None), x_github_event: str | None = Header(default=None)):
        secret = settings.github_webhook_secret.get_secret_value()
        body = await request.body()
        if not secret or not verify_webhook_signature(secret, body, x_hub_signature_256):
            raise HTTPException(401, "invalid signature")
        if x_github_event != "pull_request":
            return {"status": "ignored", "reason": "event"}
        try:
            import json as _json
            payload = _json.loads(body)
            action, pr, repo = payload["action"], payload["pull_request"], payload["repository"]["full_name"]
            number, title = int(pr["number"]), str(pr.get("title") or "")
            text = str(pr.get("body") or "")
        except (ValueError, KeyError, TypeError):
            raise HTTPException(422, "unexpected payload")
        allowed = {x.strip().lower() for x in settings.github_allowed_repos.split(",") if x.strip()}
        if repo.lower() not in allowed:
            return {"status": "ignored", "reason": "repository is not allowed"}
        if action not in ("opened", "reopened", "ready_for_review"):
            return {"status": "ignored", "reason": "action"}
        try:
            req = CreateRunRequest(feature_description=(f"{title}\n\n{text}".strip() + " (pull request)")[:5000],
                                   pr_url=f"https://github.com/{repo}/pull/{number}")
        except ValueError:
            raise HTTPException(422, "unexpected pull request")
        run_id = str(uuid.uuid4())
        s.add(db.Run(id=run_id, status=db.QUEUED, mode="pull_request", description=req.feature_description, target_level=1,
                     pr_url=req.pr_url, assumptions=[], post_review=True,      # allowed repositories only; the review is COMMENT-only
                     warnings=["created by a GitHub webhook: confirm the requirements in the interface"]))
        db.add_event(s, run_id, "created", "webhook")
        s.commit()
        dispatch(dispatcher.derive, run_id, s)
        return {"status": "accepted", "run_id": run_id}

    @app.get("/health")
    def health():
        return {"status": "ok"}

    @app.get("/ready")
    def ready(s: Session = Depends(get_session)):
        """Liveness is /health; this also proves the database answers. The error is never returned: a connection error
        message can contain the database host or user."""
        try:
            s.execute(select(1))
        except Exception:  # noqa: BLE001 - any failure means "not ready"
            raise HTTPException(503, "database unavailable") from None
        return {"status": "ready"}

    @router.post("", status_code=202, response_model=CreatedRun, responses={413: {"description": "request body too large"}, 503: {"description": "job queue unavailable"}})
    def create_run(req: CreateRunRequest, s: Session = Depends(get_session), _rate: None = Depends(limit_rate)):
        if req.pr_url:
            check_pull_request(req.pr_url)
        run_id = str(uuid.uuid4())
        s.add(db.Run(id=run_id, status=db.QUEUED, mode="snippet" if req.code else "pull_request",
                     description=req.feature_description.strip(), target_level=req.target_level, pr_url=req.pr_url,
                     assumptions=list(req.assumptions), code=req.code, post_review=req.post_review,
                     code_hash=hashlib.sha256(req.code.encode("utf-8")).hexdigest() if req.code else None,
                     warnings=[]))
        db.add_event(s, run_id, "created", "snippet" if req.code else "pull request")
        s.commit()
        dispatch(dispatcher.derive, run_id, s)
        return CreatedRun(id=run_id, status=db.QUEUED)

    @router.get("", response_model=list[RunSummary])
    def list_runs(limit: int = Query(default=30, ge=1, le=100), s: Session = Depends(get_session)):
        rows = s.execute(select(db.Run).order_by(db.Run.created_at.desc()).limit(limit)).scalars().all()
        out = []
        for r in rows:
            counts: dict[str, int] = {}
            for x in r.results or []:
                counts[x["verdict"]] = counts.get(x["verdict"], 0) + 1
            out.append(RunSummary(id=r.id, status=r.status, mode=r.mode, description=r.description[:140],
                                  created_at=db.iso(r.created_at), counts=counts))
        return out

    @router.get("/{run_id}", response_model=RunView, responses=NOT_FOUND)
    def get_run(run_id: str, s: Session = Depends(get_session)):
        run = s.get(db.Run, run_id)
        if run is None:
            raise HTTPException(404, "run not found")
        return view(run)

    @router.get("/{run_id}/report", response_model=Report,
                responses={200: {"content": {"text/markdown": {}}}, **NOT_FOUND, **CONFLICT})
    def get_report(run_id: str, format: Literal["json", "markdown"] = Query(default="json"),
                   s: Session = Depends(get_session)):
        run = s.get(db.Run, run_id)
        if run is None:
            raise HTTPException(404, "run not found")
        if run.status not in (db.DONE, db.FAILED):
            raise HTTPException(409, f"the report is available when the run has finished (this run is '{run.status}')")
        report = build_report(view(run).model_dump(mode="json"))
        if format == "markdown":
            return Response(render_markdown(report), media_type="text/markdown; charset=utf-8")
        return report

    @router.post("/{run_id}/feedback", status_code=204, responses={**NOT_FOUND, **CONFLICT})
    def give_feedback(run_id: str, req: FeedbackRequest, s: Session = Depends(get_session)):
        run = s.get(db.Run, run_id)
        if run is None:
            raise HTTPException(404, "run not found")
        shown = {r["asvs_id"]: r["verdict"] for r in (run.results or [])}
        if run.status != db.DONE or req.asvs_id not in shown:
            raise HTTPException(409, "feedback can only be given on a finding of a finished run")
        row = s.execute(select(db.FindingFeedback).where(db.FindingFeedback.run_id == run_id,
                                                         db.FindingFeedback.asvs_id == req.asvs_id)).scalar_one_or_none()
        if row is None:
            s.add(db.FindingFeedback(run_id=run_id, asvs_id=req.asvs_id, verdict_shown=shown[req.asvs_id],
                                     label=req.label, comment=req.comment))
        else:
            row.label, row.comment = req.label, req.comment
        db.add_event(s, run_id, "feedback", f"{req.asvs_id}={req.label}")
        s.commit()
        return Response(status_code=204)

    @router.get("/{run_id}/events", response_model=list[EventView], responses=NOT_FOUND)
    def get_events(run_id: str, s: Session = Depends(get_session)):
        if s.get(db.Run, run_id) is None:
            raise HTTPException(404, "run not found")
        rows = s.execute(select(db.RunEvent).where(db.RunEvent.run_id == run_id).order_by(db.RunEvent.id)).scalars()
        return [EventView(time=db.iso(e.time), kind=e.kind, detail=e.detail) for e in rows]

    @router.post("/{run_id}/edit", response_model=RunView, responses={**NOT_FOUND, **CONFLICT})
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

    @router.post("/{run_id}/confirm", status_code=202, response_model=RunView, responses={**NOT_FOUND, **CONFLICT, 503: {"description": "job queue unavailable"}})
    def confirm_requirements(run_id: str, req: ConfirmRequest = ConfirmRequest(), s: Session = Depends(get_session)):
        check_daily_cap(s)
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

    @router.delete("/{run_id}", status_code=204, responses={**NOT_FOUND, **CONFLICT})
    def delete_run(run_id: str, s: Session = Depends(get_session)):
        run = locked(s, run_id)
        if run.status in (db.DERIVING, db.VERIFYING):
            raise HTTPException(409, "the run is being processed; delete it when it has finished")
        s.execute(delete(db.RunEvent).where(db.RunEvent.run_id == run_id))
        s.delete(run)
        s.commit()
        return Response(status_code=204)

    app.include_router(router)
    app.include_router(stats_router)
    return app
