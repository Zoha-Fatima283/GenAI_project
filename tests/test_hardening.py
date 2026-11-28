import asyncio
import logging

import pytest

from securespec.service.hardening import (
    BodyLimitMiddleware,
    JsonFormatter,
    RateLimiter,
    RedactingFilter,
    production_problems,
    redact,
)
from tests.test_service import CODE, DESC, Harness, db


# ---------------------------------------------------------------- redaction and logs
@pytest.mark.parametrize("secret", [
    "AIzaSyA1234567890abcdefghijklmnopqrstuv", "ghp_" + "a" * 36, "github_pat_" + "B" * 30, "Bearer abcdefghijklmnop.qrstuv",
    "x-api-key: supersecretvalue123", 'password="hunter2hunter2"', "token=abcdef123456", "api_key: 1234567890abcdef",
    "-----BEGIN RSA PRIVATE KEY-----\nMIIB\n-----END RSA PRIVATE KEY-----"])
def test_secrets_are_redacted(secret):
    out = redact(f"calling upstream with {secret} ok")
    assert "redacted" in out and "hunter2hunter2" not in out and "supersecretvalue123" not in out and "MIIB" not in out
    assert "AIzaSy" not in out and "ghp_" not in out


def test_configured_secret_values_are_redacted_even_without_a_known_shape():
    assert "s3cr3t-value" not in redact("failed with s3cr3t-value in url", ("s3cr3t-value",))
    assert "ab" in redact("ab", ("ab",))                          # too short to be a secret: never mangle ordinary text


def test_logging_filter_redacts_message_args_and_exceptions():
    f = RedactingFilter(("topsecret99",))
    try:
        raise RuntimeError("boom topsecret99 AIzaSyA1234567890abcdefghijklmnopqrstuv")
    except RuntimeError:
        import sys
        rec = logging.LogRecord("x", logging.ERROR, "f", 1, "failed %s", ("topsecret99",), sys.exc_info())
    f.filter(rec)
    text = JsonFormatter().format(rec)
    assert "topsecret99" not in text and "AIzaSy" not in text and '"level": "ERROR"' in text


# ---------------------------------------------------------------- rate limit
def test_rate_limiter_window_and_keys():
    t = [0.0]
    rl = RateLimiter(2, 60, clock=lambda: t[0])
    assert rl.allow("a") and rl.allow("a") and not rl.allow("a")
    assert rl.allow("b")
    t[0] = 61
    assert rl.allow("a")
    assert RateLimiter(0).allow("x")                              # 0 = off


def test_rate_limiter_memory_is_bounded():
    rl = RateLimiter(1, 60, max_keys=50)
    results = [rl.allow(f"ip{i}") for i in range(200)]
    assert len(rl._hits) <= 50 and results[:50] == [True] * 50 and not all(results)


def test_api_rate_limits_run_creation_and_webhook(tmp_path):
    h = Harness(tmp_path, rate_limit_per_minute=3)
    codes = [h.post("/runs", {"feature_description": DESC, "code": CODE}).status_code for _ in range(5)]
    assert codes == [202, 202, 202, 429, 429]
    assert h.get("/runs").status_code == 200                      # reading is not limited


def test_forwarded_header_is_ignored_unless_the_proxy_is_trusted(tmp_path):
    h = Harness(tmp_path, rate_limit_per_minute=1)
    body = {"feature_description": DESC, "code": CODE}
    assert h.http.post("/runs", json=body, headers={"X-Forwarded-For": "1.1.1.1"}).status_code == 202
    assert h.http.post("/runs", json=body, headers={"X-Forwarded-For": "2.2.2.2"}).status_code == 429   # spoofing does not help
    (tmp_path / "t").mkdir()
    h2 = Harness(tmp_path / "t", rate_limit_per_minute=1, trust_proxy_headers=True)
    assert h2.http.post("/runs", json=body, headers={"X-Forwarded-For": "9.9.9.9, 1.1.1.1"}).status_code == 202
    assert h2.http.post("/runs", json=body, headers={"X-Forwarded-For": "9.9.9.9, 2.2.2.2"}).status_code == 202   # last hop = ours


# ---------------------------------------------------------------- body limit
def test_oversized_body_is_413_before_parsing(tmp_path):
    h = Harness(tmp_path, max_body_bytes=1000)
    r = h.http.post("/runs", content=b"{" + b" " * 5000 + b"}", headers={"Content-Type": "application/json"})
    assert r.status_code == 413 and "larger than" in r.json()["detail"]
    assert h.post("/runs", {"feature_description": DESC, "code": "x = 1\n"}).status_code == 202


def test_body_limit_catches_chunked_bodies_that_never_declare_a_length():
    sent = []

    async def app(scope, receive, send):
        while True:
            m = await receive()
            if not m.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})

    async def run():
        chunks = [{"type": "http.request", "body": b"x" * 600, "more_body": True}] * 3 + [{"type": "http.request", "body": b"", "more_body": False}]
        it = iter(chunks)

        async def receive():
            return next(it)

        async def send(m):
            sent.append(m)
        await BodyLimitMiddleware(app, 1000)({"type": "http", "headers": []}, receive, send)
    asyncio.run(run())
    assert sent[0]["status"] == 413


def test_bad_content_length_is_400(tmp_path):
    h = Harness(tmp_path)
    r = h.http.post("/runs", content=b"{}", headers={"Content-Length": "abc", "Content-Type": "application/json"})
    assert r.status_code in (400, 422)


# ---------------------------------------------------------------- production mode and spend cap
def test_production_refuses_to_start_unsafe():
    assert production_problems("development", "", "", "", "", True) == []
    bad = production_problems("production", "", "", "", "acme/x", True)
    assert len(bad) == 4
    assert production_problems("production", "k", "g", "w", "acme/x", False) == []


def test_create_app_refuses_unsafe_production(tmp_path):
    with pytest.raises(RuntimeError, match="refusing to start"):
        Harness(tmp_path, environment="production")


def test_daily_spend_cap_blocks_new_verifications(tmp_path):
    h = Harness(tmp_path, daily_cost_cap_usd=1.0)
    first = h.create()
    second = h.create()
    h.post(f"/runs/{first}/confirm")
    with h.sf() as s:
        run = s.get(db.Run, first)
        run.cost_usd = 5.0
        s.commit()
    r = h.post(f"/runs/{second}/confirm")
    assert r.status_code == 429 and "daily" in r.json()["detail"]
    assert h.get(f"/runs/{second}").json()["status"] == "awaiting_confirmation"     # nothing was spent or changed


def test_cost_and_call_count_are_recorded_on_the_run(tmp_path):
    h = Harness(tmp_path)
    run_id = h.create()
    h.post(f"/runs/{run_id}/confirm")
    row = h.run_row(run_id)
    assert row.cost_usd == 0.0 and row.llm_calls == 0            # the fake verifier makes no model call


# ---------------------------------------------------------------- request id
def test_every_response_has_a_request_id_even_a_413_and_a_401(tmp_path):
    from tests.test_service import Harness
    h = Harness(tmp_path, key="k", max_body_bytes=1024)
    ok = h.http.get("/health")
    assert len(ok.headers["x-request-id"]) == 36
    assert h.http.get("/runs").headers["x-request-id"]                                            # 401
    big = h.http.post("/runs", content=b"x" * 5000, headers={"Content-Type": "application/json", **h.headers})
    assert big.status_code == 413 and big.headers["x-request-id"]


def test_a_safe_caller_id_is_reused_and_a_hostile_one_is_replaced(tmp_path):
    from tests.test_service import Harness
    h = Harness(tmp_path)
    assert h.http.get("/health", headers={"X-Request-ID": "trace-1234.abc_DEF"}).headers["x-request-id"] == "trace-1234.abc_DEF"
    for bad in ["short", "x" * 65, 'a"b\\u0000{"level":"CRITICAL"}12345', "has space 12345678", "é" * 10]:
        got = h.http.get("/health", headers={"X-Request-ID": bad.encode("latin-1", "replace")}).headers["x-request-id"]
        assert got != bad and len(got) == 36


def test_json_log_lines_include_the_request_id():
    import json
    import logging

    from securespec.service.hardening import JsonFormatter, request_id_var
    token = request_id_var.set("req-abcdef12")
    try:
        rec = logging.LogRecord("x", logging.INFO, __file__, 1, "hello", (), None)
        assert json.loads(JsonFormatter().format(rec))["request_id"] == "req-abcdef12"
    finally:
        request_id_var.reset(token)
    rec = logging.LogRecord("x", logging.INFO, __file__, 1, "hello", (), None)
    assert json.loads(JsonFormatter().format(rec))["request_id"] == "-"
