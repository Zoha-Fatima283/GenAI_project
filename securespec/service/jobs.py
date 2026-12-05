"""Background jobs: requirement derivation and verification of ONE run.

Plain functions with injected dependencies. The Celery tasks (worker.py) are thin wrappers, so the whole
flow can be tested without Redis, an LLM or GitHub.

Safety rules enforced here (deterministic code, proposal section 4):
  * a verifier that is missing, crashes, times out, returns garbage or answers for another requirement
    yields Insufficient Evidence with a flag, never Satisfied or Violated;
  * Satisfied / Violated without validated evidence is downgraded (schemas.downgraded_if_unsupported);
  * a job is idempotent: Celery may deliver a task twice, and only the first delivery runs.
"""
import importlib
import logging
import types
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor, wait
from dataclasses import dataclass
from functools import lru_cache
from typing import Protocol

from sqlalchemy import update
from sqlalchemy.orm import Session

from securespec.context import ChangedFile, DictSource, build_context
from securespec.context.tools import RepoContext
from securespec.github_client import GitHubClient, build_token_provider, installation_id_from, load_pr_task, parse_pr_url
from securespec.pipeline import DerivationRun
from securespec.report import build_report, render_review_body
from securespec.review import confirmed_requirements
from securespec.schemas import DerivedRequirement, Source, Verdict, VerificationResult
from securespec.service import db
from securespec.service.alerts import send_alerts_for
from securespec.service.errors import user_message
from securespec.service.settings import ServiceSettings
from securespec.verify.budget import RunBudget
from securespec.verify.invariants import enforce
from securespec.verify.semgrep_runner import analyse_context

log = logging.getLogger("securespec.service")

Verifier = Callable[[DerivedRequirement, RepoContext], VerificationResult]
SNIPPET_PATH = "snippet.py"


@dataclass
class Deps:
    session_factory: Callable[[], Session]
    settings: ServiceSettings
    derive: Callable[[str, int], DerivationRun]
    verifier: Verifier
    github_client_factory: Callable[[], GitHubClient]
    verifier_warning: str | None = None
    smtp_factory: Callable | None = None              # tests inject a fake; None = smtplib.SMTP


class Dispatcher(Protocol):
    def derive(self, run_id: str) -> None: ...
    def verify(self, run_id: str) -> None: ...


class InlineDispatcher:
    """Runs jobs in the calling thread. For tests and for development without Redis."""

    def __init__(self, deps: Deps):
        self.deps = deps

    def derive(self, run_id: str) -> None:
        run_derivation(self.deps, run_id)

    def verify(self, run_id: str) -> None:
        run_verification(self.deps, run_id)


# ---------------------------------------------------------------- defaults
@lru_cache(maxsize=1)
def _retriever():
    from securespec.derive import default_retriever  # loads the ASVS index and embeddings once per process
    return default_retriever()


def default_derive(description: str, target_level: int) -> DerivationRun:
    from securespec.pipeline import derive_requirements
    return derive_requirements(description, target_level=target_level, retriever=_retriever())


def unavailable_verifier(req: DerivedRequirement, ctx: RepoContext) -> VerificationResult:
    """Used when no verification engine is installed. It says so instead of inventing a verdict."""
    return VerificationResult(
        asvs_id=req.requirement.asvs_id, verdict=Verdict.INSUFFICIENT, source=Source.NONE,
        explanation="No verification engine is configured in this deployment, so this requirement was not checked.",
        missing_context=["verification engine is not installed"] + ctx.missing_context(),
        flags=["verifier_unavailable"])


def load_verifier(path: str) -> tuple[Verifier, str | None]:
    """'module:function' -> (callable, warning). A broken or missing engine degrades to unavailable_verifier, loudly."""
    try:
        module, _, attr = path.partition(":")
        fn = getattr(importlib.import_module(module), attr)
        if not callable(fn):
            raise TypeError("not callable")
        return fn, None
    except Exception as e:                                    # ImportError, AttributeError, anything raised at import time
        log.warning("verifier %s could not be loaded: %r", path, e)
        return unavailable_verifier, (f"verifier '{path}' could not be loaded ({type(e).__name__}); "
                                      "no requirement was verified")


# ---------------------------------------------------------------- helpers
def make_github_client_factory(app_settings, svc: ServiceSettings) -> Callable[[], GitHubClient]:
    """The one place that builds a GitHub client from the settings (GitHub App when registered, else the PAT). Used by the worker
    for the jobs and by the API for the early check of a pull request URL."""
    creds = types.SimpleNamespace(github_token=app_settings.github_token, github_app_id=svc.github_app_id,
                                  github_private_key_path=svc.github_private_key_path)
    return lambda: GitHubClient(build_token_provider(creds, installation_id_from(svc.github_installation_id)))


def safe_error(e: BaseException) -> str:
    """Text that may be shown to the user: a short plain sentence (securespec.service.errors). The technical detail stays in
    the server log, which the callers write with the run id."""
    return user_message(e)


def fail_run(deps: Deps, run_id: str, message: str) -> None:
    with deps.session_factory() as s:
        if db.cas_status(s, run_id, [db.QUEUED, db.DERIVING, db.AWAITING, db.VERIFYING], db.FAILED,
                         error=message, code=None):
            db.add_event(s, run_id, "failed", message)
        s.commit()


def _insufficient(req: DerivedRequirement, why: str, flag: str) -> VerificationResult:
    return VerificationResult(asvs_id=req.requirement.asvs_id, verdict=Verdict.INSUFFICIENT, source=Source.NONE,
                              explanation=why, missing_context=[why], flags=[flag])


def check_result(req: DerivedRequirement, res: object, ctx: RepoContext | None = None) -> VerificationResult:
    if not isinstance(res, VerificationResult):
        return _insufficient(req, "the verifier returned an invalid result; a human should check this requirement",
                             "verifier_invalid_result")
    if res.asvs_id != req.requirement.asvs_id:
        return _insufficient(req, "the verifier answered for a different requirement; a human should check this one",
                             "wrong_requirement_id")
    res = res.downgraded_if_unsupported()                     # never silently invent certainty
    return enforce(res, ctx) if ctx is not None else res      # evidence must be real; never Satisfied over unread code


def _verify_one(verifier: Verifier, req: DerivedRequirement, ctx: RepoContext) -> VerificationResult:
    try:
        return check_result(req, verifier(req, ctx), ctx)
    except Exception as e:
        log.exception("verifier failed for %s", req.requirement.asvs_id)
        return _insufficient(req, f"verification failed ({type(e).__name__}); a human should check this requirement",
                             "verifier_error")


def verify_all(deps: Deps, ctx: RepoContext, reqs: list[DerivedRequirement]) -> list[VerificationResult]:
    """Verify requirements in parallel (at most settings.verify_workers at a time, Table 14), each with its own
    read budget. Results keep the order of `reqs`. Whatever has not finished at the deadline is Insufficient."""
    pool = ThreadPoolExecutor(max_workers=max(1, deps.settings.verify_workers))
    futures = [pool.submit(_verify_one, deps.verifier, r, ctx.fork()) for r in reqs]
    done, pending = wait(futures, timeout=deps.settings.run_timeout_s)
    pool.shutdown(wait=False, cancel_futures=True)           # running threads cannot be killed; they finish unseen
    run = getattr(ctx, "run", None)
    if run is not None and pending:
        run.cancel_event.set()                               # abandoned threads stop spending at their next model call
    return [f.result() if f in done else
            _insufficient(r, "verification did not finish within the run time limit", "timeout")
            for r, f in zip(reqs, futures)]


def make_context(deps: Deps, mode: str, code: str | None, pr_url: str | None,
                 assumptions: list[str]) -> tuple[RepoContext, GitHubClient | None, str | None]:
    if mode == "snippet":
        if not code:
            raise ValueError("the pasted code is no longer available")
        ctx = build_context(DictSource({SNIPPET_PATH: code}), [ChangedFile(path=SNIPPET_PATH)], assumptions=assumptions)
        return ctx, None, None
    client = deps.github_client_factory()
    try:
        task = load_pr_task(client, pr_url or "")
        ctx = build_context(task.source, task.changed, commit=task.pr.head_sha, assumptions=assumptions)
    except Exception:
        client.close()
        raise
    if task.files_truncated:
        ctx.bundle.notes.append("the pull request has more files than were fetched; the rest were NOT analysed")
    if task.removed:
        ctx.bundle.notes.append(f"{len(task.removed)} file(s) deleted by the pull request were not analysed")
    return ctx, client, task.pr.head_sha


def post_review_for(deps: Deps, run_id: str) -> None:
    """Post the finished run as ONE comment-only review on the pull request. Never raises, never fails the run: a problem
    is recorded as a warning and an event. Posted at most once (review_url is the marker)."""
    with deps.session_factory() as s:
        run = s.get(db.Run, run_id)
        if run is None or not run.post_review or run.mode != "pull_request" or run.review_url or run.status != db.DONE:
            return
        data = {"id": run.id, "status": run.status, "mode": run.mode, "description": run.description,
                "target_level": run.target_level, "pr_url": run.pr_url, "head_sha": run.head_sha,
                "assumptions": list(run.assumptions or []), "derivation": run.derivation, "results": run.results,
                "context": run.context, "warnings": list(run.warnings or []), "error": run.error}
        pr_url, head_sha = run.pr_url or "", run.head_sha or ""
    client = None
    try:
        owner, repo, number = parse_pr_url(pr_url)
        link = f"{deps.settings.public_url.rstrip('/')}/?run={run_id}" if deps.settings.public_url else None
        body = render_review_body(build_report(data), link)
        client = deps.github_client_factory()
        posted = client.post_review(owner, repo, number, commit_id=head_sha, body=body)
        outcome, detail = "review_posted", posted.url or ""
    except Exception as e:
        log.warning("posting the review for run %s failed: %s", run_id, type(e).__name__)
        outcome, detail, posted = "review_failed", safe_error(e), None
    finally:
        if client is not None:
            client.close()
    with deps.session_factory() as s:
        run = s.get(db.Run, run_id)
        if posted is not None:
            run.review_url = (posted.url or "posted")[:300]
        else:
            run.warnings = list(run.warnings or []) + [f"the review could not be posted to GitHub ({detail})"]
        db.add_event(s, run_id, outcome, detail)
        s.commit()


# ---------------------------------------------------------------- jobs
def run_derivation(deps: Deps, run_id: str) -> str:
    with deps.session_factory() as s:
        if not db.cas_status(s, run_id, [db.QUEUED], db.DERIVING):
            s.rollback()
            return "skipped"
        db.add_event(s, run_id, "derive_started")
        run = s.get(db.Run, run_id)
        description, level = run.description, run.target_level
        s.commit()
    try:
        result = deps.derive(description, level)
        payload = result.model_dump(mode="json")
    except Exception as e:
        log.exception("derivation failed for run %s", run_id)
        fail_run(deps, run_id, safe_error(e))
        return "failed"
    with deps.session_factory() as s:
        earlier = list(s.get(db.Run, run_id).warnings or [])                  # e.g. 'created by a webhook'
        if db.cas_status(s, run_id, [db.DERIVING], db.AWAITING, derivation=payload, warnings=earlier + list(result.warnings)):
            db.add_event(s, run_id, "derive_finished", f"{len(result.requirements)} requirements listed")
        s.commit()
    return "done"


def run_verification(deps: Deps, run_id: str) -> str:
    with deps.session_factory() as s:
        started = s.execute(update(db.Run).where(db.Run.id == run_id, db.Run.status == db.VERIFYING,
                                                 db.Run.verify_started_at.is_(None))
                            .values(verify_started_at=db.utcnow(), updated_at=db.utcnow()))
        if started.rowcount != 1:
            s.rollback()
            return "skipped"
        db.add_event(s, run_id, "verify_started")
        run = s.get(db.Run, run_id)
        mode, code, pr_url = run.mode, run.code, run.pr_url
        assumptions, derivation = list(run.assumptions or []), run.derivation
        s.commit()
    client = None
    try:
        reqs = confirmed_requirements(DerivationRun.model_validate(derivation))
        ctx, client, head_sha = make_context(deps, mode, code, pr_url, assumptions)
        ctx.run = RunBudget(deadline_s=deps.settings.run_timeout_s, max_cost_usd=deps.settings.run_cost_cap_usd,
                            price_in_per_m=deps.settings.price_in_per_m, price_out_per_m=deps.settings.price_out_per_m)
        if deps.settings.semgrep_enabled:
            ctx.static = analyse_context(ctx, timeout_s=deps.settings.semgrep_timeout_s)      # once per run, shared by all forks
            if not ctx.static.ran:
                ctx.bundle.notes.append(f"static analysis did not run ({ctx.static.error}); no requirement can be Satisfied")
        results = verify_all(deps, ctx, reqs)
    except Exception as e:
        log.exception("verification failed for run %s", run_id)
        fail_run(deps, run_id, safe_error(e))
        return "failed"
    finally:
        if client is not None:
            client.close()
    with deps.session_factory() as s:
        run = s.get(db.Run, run_id)
        warnings = list(run.warnings or []) + ([deps.verifier_warning] if deps.verifier_warning else [])
        if db.cas_status(s, run_id, [db.VERIFYING], db.DONE, results=[r.model_dump(mode="json") for r in results],
                         context=ctx.bundle.model_dump(mode="json"), head_sha=head_sha, warnings=warnings, code=None,
                         cost_usd=round(ctx.run.spent_usd, 6), llm_calls=ctx.run.calls):
            db.add_event(s, run_id, "verify_finished", ", ".join(f"{r.asvs_id}={r.verdict.value}" for r in results))
        s.commit()
    post_review_for(deps, run_id)
    send_alerts_for(deps, run_id)
    return "done"
