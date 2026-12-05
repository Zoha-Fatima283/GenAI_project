"""Plain-language run errors and the early pull request check (POST /runs). No model call anywhere."""
import httpx
import pytest
from pydantic import BaseModel, ValidationError
from sqlalchemy import select

from securespec.github_client import AuthError, GitHubError, NotFound, RateLimited
from securespec.llm import LLMError
from securespec.service import db
from securespec.service.errors import (
    MSG_GITHUB_DOWN,
    MSG_INTERNAL,
    MSG_MODEL_BUSY,
    MSG_PR_NOT_FOUND,
    MSG_REPO_NOT_ENABLED,
    MSG_TIMEOUT,
    user_message,
)
from tests.gh_helpers import fake_github, pr_routes
from tests.test_service import CODE, DESC, Harness

PR = "https://github.com/acme/shop/pull/5"
LEAKS = ("NotFound", "AuthError", "RateLimited", "GitHubError", "GitHub API error", "ServerError", "ClientError", "LLMError",
         "RESOURCE_EXHAUSTED", "Traceback", "token", "ghp_", "AIza")


def google_error(name, code, status):
    """Shaped like google.genai.errors.APIError: module 'google...', integer .code and string .status."""
    cls = type(name, (Exception,), {"__module__": "google.genai.errors"})
    e = cls(f"{code} {status}. secret text AIzaSyDONOTLEAK")
    e.code, e.status = code, status
    return e


def wrapped(cause):
    try:
        try:
            raise cause
        except Exception as e:
            raise LLMError(f"LLM request failed: {type(e).__name__}: {e}") from e
    except LLMError as w:
        return w


# ---------------------------------------------------------------- the mapping itself
@pytest.mark.parametrize("exc,expected", [
    (NotFound(404, "not_found", "not found, or the token has no access to it"), MSG_PR_NOT_FOUND),
    (AuthError(403, "forbidden", "the token lacks permission for this repository or action"), MSG_PR_NOT_FOUND),
    (AuthError(401, "unauthorized", "the GitHub token is missing, expired or revoked"), MSG_PR_NOT_FOUND),
    (RateLimited(403, 123), MSG_GITHUB_DOWN),
    (GitHubError(0, "network", "could not reach GitHub"), MSG_GITHUB_DOWN),
    (GitHubError(503, "server_error", "unexpected response from GitHub"), MSG_GITHUB_DOWN),
    (GitHubError(200, "bad_response", "GitHub returned a response that is not JSON"), MSG_GITHUB_DOWN),
    (google_error("ClientError", 429, "RESOURCE_EXHAUSTED"), MSG_MODEL_BUSY),
    (google_error("ServerError", 503, "UNAVAILABLE"), MSG_MODEL_BUSY),
    (google_error("ServerError", 504, "DEADLINE_EXCEEDED"), MSG_MODEL_BUSY),
    (wrapped(google_error("ClientError", 429, "RESOURCE_EXHAUSTED")), MSG_MODEL_BUSY),     # llm.py wraps the Google error in LLMError
    (wrapped(google_error("ServerError", 503, "UNAVAILABLE")), MSG_MODEL_BUSY),
    (TimeoutError("x"), MSG_TIMEOUT),
    (google_error("ClientError", 400, "INVALID_ARGUMENT"), MSG_INTERNAL),                  # a bad request is not 'busy'
    (LLMError("GEMINI_API_KEY is not set"), MSG_INTERNAL),
    (RuntimeError("secret AIzaSyDONOTLEAK " + "ghp_" + "a" * 36), MSG_INTERNAL),
])
def test_known_errors_map_to_plain_messages(exc, expected):
    assert user_message(exc) == expected
    assert not any(w in user_message(exc) for w in ("NotFound", "AuthError", "RateLimited", "GitHub API error", "ServerError", "ClientError", "LLMError", "AIza", "ghp_"))


def test_exact_messages_users_see():
    assert MSG_PR_NOT_FOUND == ("We could not find this pull request. Check the link, and check that the Ship It? GitHub App is "
                                "installed on the repository.")
    assert MSG_REPO_NOT_ENABLED == "This repository is not enabled for Ship It?"
    assert MSG_GITHUB_DOWN == "GitHub did not answer. Try again in a few minutes."
    assert MSG_MODEL_BUSY == "The AI service is busy or its daily limit is used up. Nothing was verified; try again later."


def test_validation_text_is_shown_without_class_but_pydantic_errors_are_not_echoed():
    assert user_message(ValueError("the pasted code is no longer available")) == "the pasted code is no longer available"

    class M(BaseModel):
        x: int

    with pytest.raises(ValidationError) as ei:
        M.model_validate({"x": "not a number SECRETINPUT"})
    assert user_message(ei.value) == MSG_INTERNAL


# ---------------------------------------------------------------- run errors end to end
def test_model_busy_during_derivation_fails_the_run_with_the_plain_message(tmp_path):
    def derive(d, level):
        raise wrapped(google_error("ClientError", 429, "RESOURCE_EXHAUSTED"))

    h = Harness(tmp_path, derive=derive)
    v = h.get(f"/runs/{h.create()}").json()
    assert v["status"] == "failed" and v["error"] == MSG_MODEL_BUSY
    assert not any(w in str(v) for w in LEAKS)


def test_github_outage_during_verification_gives_the_plain_message(tmp_path):
    h = Harness(tmp_path, github=lambda: fake_github({("GET", "/repos/acme/shop/pulls/5"): httpx.Response(503)}))
    run_id = h.create(code=None, pr_url=PR)
    h.post(f"/runs/{run_id}/confirm")
    v = h.get(f"/runs/{run_id}").json()
    assert v["status"] == "failed" and v["error"] == MSG_GITHUB_DOWN
    assert not any(w in str(v) for w in LEAKS)


# ---------------------------------------------------------------- the early check at POST /runs
def runs_in_db(h):
    with h.sf() as s:
        return len(s.execute(select(db.Run)).scalars().all())


def body(pr_url=PR):
    return {"feature_description": DESC, "pr_url": pr_url}


def test_missing_pull_request_is_refused_at_once_without_creating_a_run(tmp_path):
    h = Harness(tmp_path, early_github=lambda: fake_github(pr_routes()))                       # only pull request 5 exists
    r = h.post("/runs", body("https://github.com/acme/shop/pull/9999"))
    assert r.status_code == 422 and r.json()["detail"] == MSG_PR_NOT_FOUND
    assert runs_in_db(h) == 0
    assert not any(w in r.text for w in LEAKS)


def test_existing_pull_request_is_accepted(tmp_path):
    h = Harness(tmp_path, github=lambda: fake_github(pr_routes()), early_github=lambda: fake_github(pr_routes()))
    r = h.post("/runs", body())
    assert r.status_code == 202 and runs_in_db(h) == 1


def test_no_access_is_refused_with_the_same_message(tmp_path):
    h = Harness(tmp_path, early_github=lambda: fake_github({("GET", "/repos/acme/shop/pulls/5"): httpx.Response(403, json={"message": "x"})}))
    r = h.post("/runs", body())
    assert r.status_code == 422 and r.json()["detail"] == MSG_PR_NOT_FOUND and runs_in_db(h) == 0


def test_github_outage_or_rate_limit_at_post_time_is_a_503_with_the_plain_message(tmp_path):
    for resp in (httpx.Response(503), httpx.Response(429), httpx.Response(403, headers={"x-ratelimit-remaining": "0"})):
        h = Harness(tmp_path, early_github=lambda resp=resp: fake_github({("GET", "/repos/acme/shop/pulls/5"): resp}))
        r = h.post("/runs", body())
        assert r.status_code == 503 and r.json()["detail"] == MSG_GITHUB_DOWN and runs_in_db(h) == 0


def test_repository_not_on_the_allow_list_is_refused_without_calling_github(tmp_path):
    def must_not_be_called():
        pytest.fail("GitHub must not be read for a repository that is not enabled")

    h = Harness(tmp_path, early_github=must_not_be_called, github_allowed_repos="other/repo, acme/shop2")
    r = h.post("/runs", body())
    assert r.status_code == 422 and r.json()["detail"] == MSG_REPO_NOT_ENABLED and runs_in_db(h) == 0


def test_allow_list_match_is_case_insensitive_and_lets_the_run_through(tmp_path):
    h = Harness(tmp_path, github=lambda: fake_github(pr_routes()), early_github=lambda: fake_github(pr_routes()), github_allowed_repos="ACME/Shop")
    assert h.post("/runs", body()).status_code == 202


def test_empty_allow_list_keeps_manual_runs_open(tmp_path):
    h = Harness(tmp_path, github=lambda: fake_github(pr_routes()), early_github=lambda: fake_github(pr_routes()), github_allowed_repos="")
    assert h.post("/runs", body()).status_code == 202


def test_pasted_code_never_touches_github(tmp_path):
    def must_not_be_called():
        pytest.fail("snippet runs do not need GitHub")

    h = Harness(tmp_path, early_github=must_not_be_called)
    assert h.post("/runs", {"feature_description": DESC, "code": CODE}).status_code == 202


def test_missing_credentials_do_not_block_the_run_the_job_reports_it(tmp_path):
    def no_credentials():
        raise RuntimeError("no GitHub credentials configured")

    h = Harness(tmp_path, early_github=no_credentials)
    assert h.post("/runs", body()).status_code == 202 and runs_in_db(h) == 1


def test_without_a_github_factory_the_early_check_is_skipped(tmp_path):
    h = Harness(tmp_path)                                                                       # create_app(..., no factory), as in other tests
    assert h.post("/runs", body("https://github.com/acme/shop/pull/9999")).status_code == 202
