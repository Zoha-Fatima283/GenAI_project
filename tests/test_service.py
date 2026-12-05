import os
import threading
import time

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import sessionmaker

from securespec.pipeline import DerivationRun
from securespec.schemas import AsvsRequirement, DerivedRequirement, EvidenceSpan, ReqClass, Source, Verdict, VerificationResult
from securespec.service import db, jobs
from securespec.service.api import create_app
from securespec.service.errors import MSG_PR_NOT_FOUND
from securespec.service.jobs import Deps, InlineDispatcher, unavailable_verifier
from securespec.service.settings import ServiceSettings
from tests.gh_helpers import HEAD, fake_github, pr_routes

CODE = "from fastapi import FastAPI\napp = FastAPI()\n\n@app.get('/x/{i}')\ndef x(i: int):\n    return i\n"
DESC = "An endpoint that returns an invoice by its ID to the logged-in user"


def req(n, cls=ReqClass.MANDATORY, level=1, verifiability="code"):
    r = AsvsRequirement(asvs_id=f"v5.0.0-8.2.{n}", chapter="Authorization", section="Access", text=f"Verify rule {n}.",
                        level=level, verifiability=verifiability)
    return DerivedRequirement(requirement=r, cls=cls, reason="because", trigger_phrase="by its ID")


def fake_derive(n_mandatory=2):
    def derive(description, level):
        reqs = [req(i) for i in range(1, n_mandatory + 1)]
        reqs += [req(90, ReqClass.RECOMMENDED, level=2), req(91, ReqClass.NOT_APPLICABLE, verifiability="process")]
        return DerivationRun(description=description, target_level=level, capabilities=["object_access_by_id"],
                             requirements=reqs, warnings=["demo warning"])
    return derive


def satisfied_verifier(r, ctx):
    return VerificationResult(asvs_id=r.requirement.asvs_id, verdict=Verdict.SATISFIED, source=Source.SEMANTIC_ONLY,
                              evidence=[EvidenceSpan(file="snippet.py", start_line=4, end_line=4, quoted_code="@app.get('/x/{i}')")],
                              explanation="control found")


class Harness:
    def __init__(self, tmp_path, derive=None, verifier=None, key="", github=None, run_timeout_s=5.0, workers=3, early_github=None, **settings_kw):
        # TEST_DATABASE_URL=postgresql+psycopg://... runs the same tests against PostgreSQL (tables are recreated per test)
        self.engine = db.make_engine(os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 't.db'}")
        db.Base.metadata.drop_all(self.engine)
        db.Base.metadata.create_all(self.engine)
        self.settings = ServiceSettings(service_api_key=key, run_timeout_s=run_timeout_s, verify_workers=workers, semgrep_enabled=False, **settings_kw,
                                        _env_file=None)
        self.sf = sessionmaker(self.engine, expire_on_commit=False)
        self.deps = Deps(session_factory=self.sf, settings=self.settings, derive=derive or fake_derive(),
                         verifier=verifier or satisfied_verifier,
                         github_client_factory=github or (lambda: pytest.fail("GitHub must not be used")))
        self.app = create_app(self.settings, self.engine, InlineDispatcher(self.deps), github_client_factory=early_github)
        self.http = TestClient(self.app)
        self.headers = {"X-API-Key": key} if key else {}

    def post(self, path, json=None):
        return self.http.post(path, json=json, headers=self.headers)

    def get(self, path):
        return self.http.get(path, headers=self.headers)

    def create(self, **over):
        body = {"feature_description": DESC, "code": CODE, **over}
        r = self.post("/runs", body)
        assert r.status_code == 202, r.text
        return r.json()["id"]

    def run_row(self, run_id):
        with self.sf() as s:
            return s.get(db.Run, run_id)

    def events(self, run_id):
        return [e["kind"] for e in self.get(f"/runs/{run_id}/events").json()]


@pytest.fixture
def h(tmp_path):
    return Harness(tmp_path)


# ---------------------------------------------------------------- input validation (F1)
@pytest.mark.parametrize("body,fragment", [
    ({"feature_description": "short", "code": CODE}, "at least 10"),
    ({"feature_description": DESC}, "exactly one of"),
    ({"feature_description": DESC, "code": CODE, "pr_url": "https://github.com/a/b/pull/1"}, "exactly one of"),
    ({"feature_description": DESC, "code": ""}, "exactly one of"),
    ({"feature_description": DESC, "pr_url": "https://evil.example/a/b/pull/1"}, "github.com"),
    ({"feature_description": DESC, "pr_url": "https://github.com/a/b/issues/1"}, "pull request URL"),
    ({"feature_description": DESC, "code": "def f(:\n"}, "not valid Python"),
    ({"feature_description": DESC, "code": "x = 1\n" * 201}, "at most 200 lines"),
    ({"feature_description": DESC, "code": "# " + "p" * 90_000}, "larger than 80 KB"),
    ({"feature_description": DESC, "code": CODE, "target_level": 4}, "less than or equal to 3"),
    ({"feature_description": DESC, "code": CODE, "assumptions": ["a"] * 11}, "at most 10 assumptions"),
    ({"feature_description": DESC, "code": CODE, "assumptions": ["a" * 501]}, "500 characters"),
    ({"feature_description": "d" * 5001, "code": CODE}, "at most 5000"),
])
def test_invalid_input_is_rejected_with_a_clear_message(h, body, fragment):
    r = h.post("/runs", body)
    assert r.status_code == 422 and fragment in r.text
    with h.sf() as s:
        assert s.execute(select(db.Run)).first() is None          # nothing was stored


def test_pr_url_is_normalised(h):
    r = h.post("/runs", {"feature_description": DESC, "pr_url": " https://github.com/acme/shop/pull/5/files "})
    assert r.status_code == 202
    assert h.get(f"/runs/{r.json()['id']}").json()["pr_url"] == "https://github.com/acme/shop/pull/5"


# ---------------------------------------------------------------- the two-phase flow
def test_full_snippet_flow(h):
    run_id = h.create(assumptions=["authentication is enforced by an API gateway"])
    v = h.get(f"/runs/{run_id}").json()
    assert v["status"] == "awaiting_confirmation" and v["mode"] == "snippet" and v["warnings"] == ["demo warning"]
    assert [d["cls"] for d in v["derivation"]["requirements"]] == ["Mandatory", "Mandatory", "Recommended", "Not applicable"]
    assert v["results"] is None and "code" not in v

    r = h.post(f"/runs/{run_id}/confirm")
    assert r.status_code == 202
    v = h.get(f"/runs/{run_id}").json()
    assert v["status"] == "done" and v["error"] is None
    assert [x["asvs_id"] for x in v["results"]] == ["v5.0.0-8.2.1", "v5.0.0-8.2.2"]       # Mandatory ones only
    assert v["context"]["analysed"] == ["snippet.py"] and v["context"]["assumptions"] == ["authentication is enforced by an API gateway"]
    assert h.events(run_id) == ["created", "derive_started", "derive_finished", "confirmed", "verify_started", "verify_finished"]


def test_pasted_code_is_removed_when_the_run_ends_but_its_hash_stays(h):
    run_id = h.create()
    assert h.run_row(run_id).code == CODE                         # kept while the run needs it
    h.post(f"/runs/{run_id}/confirm")
    row = h.run_row(run_id)
    assert row.code is None and len(row.code_hash) == 64 and row.status == "done"


def test_code_is_removed_when_a_run_fails_too(tmp_path):
    h = Harness(tmp_path, derive=lambda d, l: (_ for _ in ()).throw(RuntimeError("boom")))
    run_id = h.create()
    assert h.run_row(run_id).status == "failed" and h.run_row(run_id).code is None


def test_edit_promote_demote_remove_are_applied_and_logged(h):
    run_id = h.create()
    assert h.post(f"/runs/{run_id}/edit", {"action": "promote", "asvs_id": "v5.0.0-8.2.90"}).status_code == 200
    assert h.post(f"/runs/{run_id}/edit", {"action": "demote", "asvs_id": "v5.0.0-8.2.1"}).status_code == 200
    r = h.post(f"/runs/{run_id}/edit", {"action": "remove", "asvs_id": "v5.0.0-8.2.91"})
    classes = {d["requirement"]["asvs_id"]: d["cls"] for d in r.json()["derivation"]["requirements"]}
    assert classes == {"v5.0.0-8.2.1": "Recommended", "v5.0.0-8.2.2": "Mandatory", "v5.0.0-8.2.90": "Mandatory"}
    assert [(e["action"], e["asvs_id"]) for e in r.json()["derivation"]["edit_log"]] == [
        ("promote", "v5.0.0-8.2.90"), ("demote", "v5.0.0-8.2.1"), ("remove", "v5.0.0-8.2.91")]
    assert h.events(run_id).count("edit") == 3
    h.post(f"/runs/{run_id}/confirm")
    assert sorted(x["asvs_id"] for x in h.get(f"/runs/{run_id}").json()["results"]) == ["v5.0.0-8.2.2", "v5.0.0-8.2.90"]


def test_edit_errors(h):
    run_id = h.create()
    assert h.post(f"/runs/{run_id}/edit", {"action": "promote", "asvs_id": "v5.0.0-0.0.0"}).status_code == 404
    assert h.post(f"/runs/{run_id}/edit", {"action": "promote", "asvs_id": "v5.0.0-8.2.1"}).status_code == 422   # already Mandatory
    assert h.post(f"/runs/{run_id}/edit", {"action": "delete", "asvs_id": "v5.0.0-8.2.1"}).status_code == 422
    assert h.post("/runs/nope/edit", {"action": "remove", "asvs_id": "x" * 5}).status_code == 404


def test_confirm_specific_ids_and_guards(h):
    run_id = h.create()
    assert h.post(f"/runs/{run_id}/confirm", {"asvs_ids": ["v5.0.0-8.2.91"]}).status_code == 422     # not applicable
    assert h.post(f"/runs/{run_id}/confirm", {"asvs_ids": ["v5.0.0-1.1.1"]}).status_code == 404       # not in the list
    assert h.get(f"/runs/{run_id}").json()["status"] == "awaiting_confirmation"                        # nothing happened
    assert h.post(f"/runs/{run_id}/confirm", {"asvs_ids": ["v5.0.0-8.2.90"]}).status_code == 202       # a Recommended one
    assert [x["asvs_id"] for x in h.get(f"/runs/{run_id}").json()["results"]] == ["v5.0.0-8.2.90"]


def test_nothing_to_confirm_is_rejected(tmp_path):
    h = Harness(tmp_path, derive=lambda d, l: DerivationRun(description=d, requirements=[req(1, ReqClass.NOT_APPLICABLE)]))
    run_id = h.create()
    r = h.post(f"/runs/{run_id}/confirm")
    assert r.status_code == 422 and "nothing to verify" in r.text
    assert h.get(f"/runs/{run_id}").json()["status"] == "awaiting_confirmation"


def test_state_guards_after_confirmation(h):
    run_id = h.create()
    h.post(f"/runs/{run_id}/confirm")
    assert h.post(f"/runs/{run_id}/confirm").status_code == 409
    assert h.post(f"/runs/{run_id}/edit", {"action": "remove", "asvs_id": "v5.0.0-8.2.1"}).status_code == 409


def test_unknown_run_is_404(h):
    for path in ("/runs/nope", "/runs/nope/events"):
        assert h.get(path).status_code == 404


def test_delete_removes_the_run_and_its_events(h):
    run_id = h.create()
    assert h.http.delete(f"/runs/{run_id}", headers=h.headers).status_code == 204
    assert h.get(f"/runs/{run_id}").status_code == 404
    with h.sf() as s:
        assert s.execute(select(db.RunEvent)).first() is None
    assert h.http.delete(f"/runs/{run_id}", headers=h.headers).status_code == 404


def test_cannot_delete_a_run_that_is_being_processed(h):
    run_id = h.create()
    with h.sf() as s:
        db.cas_status(s, run_id, [db.AWAITING], db.VERIFYING)
        s.commit()
    assert h.http.delete(f"/runs/{run_id}", headers=h.headers).status_code == 409


# ---------------------------------------------------------------- authentication
def test_api_key(tmp_path):
    h = Harness(tmp_path, key="s3cret-key")
    body = {"feature_description": DESC, "code": CODE}
    assert h.http.get("/health").json() == {"status": "ok"}                              # open
    assert h.http.post("/runs", json=body).status_code == 401
    assert h.http.post("/runs", json=body, headers={"X-API-Key": "wrong"}).status_code == 401
    assert h.http.get("/runs/x").status_code == 401
    assert h.post("/runs", body).status_code == 202


def test_no_key_configured_means_open_for_local_development(h):
    assert h.http.post("/runs", json={"feature_description": DESC, "code": CODE}).status_code == 202


# ---------------------------------------------------------------- failures are safe
def test_derivation_failure_hides_internal_details(tmp_path):
    h = Harness(tmp_path, derive=lambda d, l: (_ for _ in ()).throw(RuntimeError("secret AIzaSyDONOTLEAK")))
    v = h.get(f"/runs/{h.create()}").json()
    assert v["status"] == "failed" and v["error"] == "internal error; see the server log"
    assert "AIza" not in str(v)


def test_known_validation_errors_are_shown(tmp_path):
    h = Harness(tmp_path, derive=lambda d, l: (_ for _ in ()).throw(ValueError("feature description is too short")))
    assert h.get(f"/runs/{h.create()}").json()["error"] == "feature description is too short"      # no exception class name


def test_dispatch_failure_marks_the_run_failed_and_returns_503(tmp_path):
    h = Harness(tmp_path)

    class Down:
        def derive(self, run_id): raise ConnectionError("broker down")
        def verify(self, run_id): raise ConnectionError("broker down")

    app = create_app(h.settings, h.engine, Down())
    c = TestClient(app)
    r = c.post("/runs", json={"feature_description": DESC, "code": CODE})
    assert r.status_code == 503
    with h.sf() as s:
        run = s.execute(select(db.Run)).scalar_one()
        assert run.status == "failed" and run.code is None and "unavailable" in run.error


def test_lifespan_creates_the_tables(tmp_path):
    engine = db.make_engine(f"sqlite:///{tmp_path / 'fresh.db'}")
    h = Harness(tmp_path)
    with TestClient(create_app(h.settings, engine, InlineDispatcher(h.deps))) as c:
        assert c.get("/health").status_code == 200
    assert "runs" in db.Base.metadata.tables and engine.dialect.has_table(engine.connect(), "runs")


# ---------------------------------------------------------------- job safety rules
def run_with_verifier(tmp_path, verifier, n_mandatory=2, **kw):
    h = Harness(tmp_path, verifier=verifier, derive=fake_derive(n_mandatory), **kw)
    run_id = h.create()
    h.post(f"/runs/{run_id}/confirm")
    return h, h.get(f"/runs/{run_id}").json()


def test_a_missing_verification_engine_never_produces_a_verdict(tmp_path):
    h, v = run_with_verifier(tmp_path, unavailable_verifier)
    assert v["status"] == "done"
    for r in v["results"]:
        assert r["verdict"] == "Insufficient Evidence" and "verifier_unavailable" in r["flags"]
        assert "verification engine is not installed" in r["missing_context"]


def test_load_verifier_degrades_loudly():
    fn, warn = jobs.load_verifier("securespec.no_such_module:verify")
    assert fn is unavailable_verifier and "could not be loaded (ModuleNotFoundError)" in warn
    fn, warn = jobs.load_verifier("securespec.service.jobs:no_such_function")
    assert fn is unavailable_verifier and "AttributeError" in warn
    fn, warn = jobs.load_verifier("securespec.service.jobs:unavailable_verifier")
    assert fn is unavailable_verifier and warn is None


def test_loader_warning_is_stored_on_the_run(tmp_path):
    h = Harness(tmp_path, verifier=unavailable_verifier)
    h.deps.verifier_warning = "verifier 'x:y' could not be loaded (ImportError); no requirement was verified"
    run_id = h.create()
    h.post(f"/runs/{run_id}/confirm")
    assert any("could not be loaded" in w for w in h.get(f"/runs/{run_id}").json()["warnings"])


def test_a_crashing_verifier_gives_insufficient_not_a_failed_run(tmp_path):
    def flaky(r, ctx):
        if r.requirement.asvs_id.endswith(".1"):
            raise RuntimeError("model said secret-token-123")
        return satisfied_verifier(r, ctx)
    h, v = run_with_verifier(tmp_path, flaky)
    first, second = v["results"]
    assert v["status"] == "done" and second["verdict"] == "Satisfied"
    assert first["verdict"] == "Insufficient Evidence" and first["flags"] == ["verifier_error"]
    assert "secret-token-123" not in str(v) and "RuntimeError" in first["explanation"]


def test_unsupported_satisfied_is_downgraded(tmp_path):
    no_evidence = lambda r, ctx: VerificationResult(asvs_id=r.requirement.asvs_id, verdict=Verdict.SATISFIED)
    _, v = run_with_verifier(tmp_path, no_evidence)
    assert all(r["verdict"] == "Insufficient Evidence" and "downgraded:no_validated_evidence" in r["flags"] for r in v["results"])


def test_wrong_requirement_id_and_garbage_results_are_not_trusted(tmp_path):
    def wrong(r, ctx):
        return satisfied_verifier(req(77), ctx)
    _, v = run_with_verifier(tmp_path, wrong)
    assert all(r["verdict"] == "Insufficient Evidence" and r["flags"] == ["wrong_requirement_id"] for r in v["results"])
    assert [r["asvs_id"] for r in v["results"]] == ["v5.0.0-8.2.1", "v5.0.0-8.2.2"]      # still the requested IDs
    _, v = run_with_verifier(tmp_path / "x" if (tmp_path / "x").mkdir() is None else tmp_path, lambda r, ctx: {"verdict": "Satisfied"})
    assert all(r["flags"] == ["verifier_invalid_result"] for r in v["results"])


def test_slow_verifier_hits_the_deadline_and_the_rest_still_finish(tmp_path):
    release = threading.Event()                                          # the slow verifier blocks until the test lets it go (10 s cap)

    def slow_first(r, ctx):
        if r.requirement.asvs_id.endswith(".1"):
            release.wait(10)
        return satisfied_verifier(r, ctx)
    start = time.time()
    try:
        _, v = run_with_verifier(tmp_path, slow_first, run_timeout_s=0.3)
        elapsed = time.time() - start
    finally:
        release.set()
    # If the run had waited for the slow thread it would have taken the full 10 s. Setup, database and HTTP calls on a slow
    # machine take a few seconds at most, so 5 s separates "did not wait" from "waited" with a wide margin (was a 0.95 s wall-time check).
    assert elapsed < 5.0
    first, second = v["results"]
    assert first["verdict"] == "Insufficient Evidence" and first["flags"] == ["timeout"]
    assert second["verdict"] == "Satisfied" and v["status"] == "done"


def test_at_most_three_requirements_run_at_once_and_order_is_kept(tmp_path):
    lock, live, peak = threading.Lock(), [0], [0]

    def probe(r, ctx):
        with lock:
            live[0] += 1
            peak[0] = max(peak[0], live[0])
        time.sleep(0.05)
        with lock:
            live[0] -= 1
        return satisfied_verifier(r, ctx)
    _, v = run_with_verifier(tmp_path, probe, n_mandatory=7)
    assert peak[0] == 3
    assert [r["asvs_id"] for r in v["results"]] == [f"v5.0.0-8.2.{i}" for i in range(1, 8)]


def test_each_requirement_gets_its_own_read_budget_and_the_snippet_context(tmp_path):
    seen = []                                                           # keep the contexts alive: ids can be reused

    def spy(r, ctx):
        seen.append((ctx, ctx.bundle.analysed, ctx._budget_left, "return i" in ctx.render_code()))
        ctx.get_slice("snippet.py", 1, 3)
        return satisfied_verifier(r, ctx)
    _, v = run_with_verifier(tmp_path, spy)
    assert len(seen) == 2 and seen[0][0] is not seen[1][0] and seen[0][0].bundle is seen[1][0].bundle
    assert all(s[1] == ["snippet.py"] and s[2] == 20_000 and s[3] for s in seen)
    searched = [x for x in v["context"]["searched"] if x["action"] == "get_slice"]
    assert len(searched) == 2                                            # both reads are in the one shared record


# ---------------------------------------------------------------- idempotence (Celery may deliver twice)
def test_derivation_runs_once_even_if_delivered_twice(tmp_path):
    calls = []
    h = Harness(tmp_path, derive=lambda d, l: calls.append(1) or fake_derive()(d, l))
    run_id = h.create()
    assert jobs.run_derivation(h.deps, run_id) == "skipped" and len(calls) == 1
    assert h.events(run_id).count("derive_started") == 1


def test_verification_runs_once_even_if_delivered_twice(tmp_path):
    calls = []
    h = Harness(tmp_path, verifier=lambda r, c: calls.append(1) or satisfied_verifier(r, c))
    run_id = h.create()
    h.post(f"/runs/{run_id}/confirm")
    n = len(calls)
    assert jobs.run_verification(h.deps, run_id) == "skipped" and len(calls) == n


def test_jobs_tolerate_a_deleted_run(h):
    assert jobs.run_derivation(h.deps, "gone") == "skipped" and jobs.run_verification(h.deps, "gone") == "skipped"


# ---------------------------------------------------------------- pull request mode (F1 + F2 + GitHub client)
def test_pull_request_flow_builds_context_from_the_head_commit(tmp_path):
    seen = {}

    def spy(r, ctx):
        seen["analysed"], seen["commit"] = ctx.bundle.analysed, ctx.bundle.commit
        seen["routes"] = [x.function for x in ctx.bundle.routes]
        seen["not_analysed"] = [(n.path, n.reason) for n in ctx.bundle.not_analysed]
        return satisfied_verifier(r, ctx)
    h = Harness(tmp_path, verifier=spy, github=lambda: fake_github(pr_routes()))
    run_id = h.create(code=None, pr_url="https://github.com/acme/shop/pull/5")
    assert h.get(f"/runs/{run_id}").json()["status"] == "awaiting_confirmation"      # derivation needs no GitHub
    h.post(f"/runs/{run_id}/confirm")
    v = h.get(f"/runs/{run_id}").json()
    assert v["status"] == "done" and v["head_sha"] == HEAD and v["mode"] == "pull_request"
    assert seen["analysed"] == ["app/routers/invoices.py"] and seen["commit"] == HEAD
    assert seen["routes"] == ["read_invoice", "read_my_invoice"] and seen["not_analysed"] == [("README.md", "not a Python file")]


def test_truncated_pull_request_says_so(tmp_path):
    many = [{"filename": f"app/f{i}.py", "status": "modified", "additions": 1, "deletions": 0} for i in range(301)]
    h = Harness(tmp_path, github=lambda: fake_github(pr_routes(many)))
    run_id = h.create(code=None, pr_url="https://github.com/acme/shop/pull/5")
    h.post(f"/runs/{run_id}/confirm")
    assert any("NOT analysed" in n for n in h.get(f"/runs/{run_id}").json()["context"]["notes"])


def test_github_failure_fails_the_run_with_a_safe_message(tmp_path):
    h = Harness(tmp_path, github=lambda: fake_github({}))                            # every call is a 404
    run_id = h.create(code=None, pr_url="https://github.com/acme/shop/pull/5")
    h.post(f"/runs/{run_id}/confirm")
    v = h.get(f"/runs/{run_id}").json()
    assert v["status"] == "failed" and v["error"] == MSG_PR_NOT_FOUND
    assert "NotFound" not in str(v) and "GitHub API error" not in str(v) and "ghp_" not in str(v)
    assert h.events(run_id)[-1] == "failed"


@pytest.mark.skipif(not os.environ.get("TEST_DATABASE_URL"), reason="needs PostgreSQL (row locks); set TEST_DATABASE_URL")
def test_two_simultaneous_confirms_have_exactly_one_winner(tmp_path):
    calls = []
    h = Harness(tmp_path, verifier=lambda r, c: calls.append(1) or (time.sleep(0.2), satisfied_verifier(r, c))[1])
    run_id = h.create()
    codes, barrier = [], threading.Barrier(2)

    def go():
        barrier.wait()
        codes.append(TestClient(h.app).post(f"/runs/{run_id}/confirm", headers=h.headers).status_code)
    threads = [threading.Thread(target=go) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(codes) == [202, 409]
    assert len(calls) == 2                                    # the two Mandatory requirements, verified once
    assert h.events(run_id).count("confirmed") == 1 and h.events(run_id).count("verify_started") == 1


def test_deeply_nested_code_is_a_422_not_a_server_error(tmp_path, monkeypatch):
    """ast.parse raises RecursionError (not SyntaxError) on hostile nesting; which inputs do it depends on the
    Python version, so the error is injected."""
    import ast as ast_module

    def boom(*a, **k):
        raise RecursionError("maximum recursion depth exceeded during ast construction")
    h = Harness(tmp_path)
    monkeypatch.setattr(ast_module, "parse", boom)
    r = h.post("/runs", {"feature_description": DESC, "code": "x = 1\n"})
    assert r.status_code == 422, r.text
    assert "not valid Python" in r.text or "too deeply nested" in r.text


def test_snippet_line_limit_counts_lines_like_python(tmp_path):
    h = Harness(tmp_path)
    ok = "\n".join(f"x{i} = {i}" for i in range(200)) + "\n"               # exactly 200 lines
    assert h.post("/runs", {"feature_description": DESC, "code": ok}).status_code == 202
    too_long = ok + "y = 1\n"
    assert h.post("/runs", {"feature_description": DESC, "code": too_long}).status_code == 422
    one_line_with_form_feeds = "x = 1  # " + "\x0c" * 500 + "\n"             # splitlines() would see 501 "lines"
    assert h.post("/runs", {"feature_description": DESC, "code": one_line_with_form_feeds}).status_code == 202


def test_report_endpoint_json_and_markdown(tmp_path):
    h = Harness(tmp_path)
    run_id = h.create()
    assert h.get(f"/runs/{run_id}/report").status_code == 409            # not finished: no report yet
    assert h.post(f"/runs/{run_id}/confirm", {}).status_code == 202
    body = h.get(f"/runs/{run_id}/report").json()
    assert body["run_id"] == run_id and body["counts"]["verified"] == 2 and body["findings"]
    md = h.http.get(f"/runs/{run_id}/report?format=markdown", headers=h.headers)
    assert md.status_code == 200 and md.headers["content-type"].startswith("text/markdown")
    assert "Ship It? security requirement report" in md.text
    assert h.get("/runs/nope/report").status_code == 404
    assert h.http.get(f"/runs/{run_id}/report?format=pdf", headers=h.headers).status_code == 422


def test_report_requires_the_api_key(tmp_path):
    h = Harness(tmp_path, key="secret")
    run_id = h.create()
    assert h.http.get(f"/runs/{run_id}/report").status_code == 401


def test_job_layer_rejects_forged_evidence_even_from_a_buggy_verifier(tmp_path):
    forged = lambda r, ctx: VerificationResult(
        asvs_id=r.requirement.asvs_id, verdict=Verdict.SATISFIED, source=Source.SEMANTIC_ONLY,
        evidence=[EvidenceSpan(file="snippet.py", start_line=6, end_line=6, quoted_code="    if user.owns(i): return i")])
    _, v = run_with_verifier(tmp_path, forged)
    assert all(r["verdict"] == "Insufficient Evidence" and any(f.startswith("downgraded:invalid_evidence") for f in r["flags"])
               for r in v["results"])


def test_job_layer_refuses_satisfied_when_code_was_not_analysed(tmp_path):
    from securespec.context import ChangedFile, DictSource, build_context
    from securespec.service import jobs
    ctx = build_context(DictSource({"snippet.py": CODE, "notes.txt": "x"}), [ChangedFile(path="snippet.py"), ChangedFile(path="notes.txt")])
    res = jobs.check_result(req(1), satisfied_verifier(req(1), ctx), ctx)
    assert res.verdict == Verdict.INSUFFICIENT and "downgraded:unread_code_could_hold_the_control" in res.flags
