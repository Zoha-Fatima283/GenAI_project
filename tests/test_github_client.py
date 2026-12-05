import hashlib
import hmac
import inspect
import io
import json
import re
import zipfile
from pathlib import Path

import httpx
import pytest

import securespec.github_client as pkg
from securespec.github_client import (
    AppTokenProvider,
    AuthError,
    GitHubClient,
    GitHubError,
    GitHubSource,
    NotFound,
    RateLimited,
    ReviewComment,
    StaticTokenProvider,
    build_token_provider,
    commentable_lines,
    filter_commentable,
    load_pr_task,
    parse_pr_url,
    verify_webhook_signature,
)
from securespec.github_client import client as client_mod
from securespec.github_client.auth import APP_PERMISSIONS
from securespec.github_client.source import extract_python_files

HEAD, BASE = "a" * 40, "b" * 40
FIXTURE = Path(__file__).parent / "fixtures" / "idor_app"
SECRET = "ghp_SUPERSECRET"


def make_client(routes, **kw):
    """routes: {(METHOD, path): httpx.Response | callable(request) -> httpx.Response}"""
    seen = []

    def handler(req):
        seen.append(req)
        h = routes.get((req.method, req.url.path))
        if h is None:
            return httpx.Response(404, json={"message": "Not Found"})
        return h(req) if callable(h) else h

    c = GitHubClient(StaticTokenProvider(SECRET), transport=httpx.MockTransport(handler), sleep=lambda s: None, **kw)
    return c, seen


def pr_payload(**over):
    d = {"title": "Add invoices", "body": "please review", "state": "open", "draft": False, "changed_files": 2,
         "additions": 10, "deletions": 2, "user": {"login": "dev"},
         "head": {"sha": HEAD, "repo": {"full_name": "fork/repo"}}, "base": {"sha": BASE, "ref": "main"}}
    d.update(over)
    return d


def fixture_zip(prefix="acme-shop-" + HEAD[:7]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p in sorted(FIXTURE.rglob("*.py")):
            z.writestr(f"{prefix}/{p.relative_to(FIXTURE).as_posix()}", p.read_text())
        z.writestr(f"{prefix}/README.md", "# shop")
    return buf.getvalue()


# ---------------------------------------------------------------- parse_pr_url
@pytest.mark.parametrize("url,expected", [
    ("https://github.com/acme/shop/pull/12", ("acme", "shop", 12)),
    ("https://github.com/acme/shop/pull/12/files", ("acme", "shop", 12)),
    ("  https://www.github.com/a-b/c.d_e/pull/7/ ", ("a-b", "c.d_e", 7)),
    ("https://github.com/acme/shop/pull/12?diff=split#x", ("acme", "shop", 12)),
])
def test_parse_pr_url_accepts(url, expected):
    assert parse_pr_url(url) == expected


@pytest.mark.parametrize("url", [
    "http://github.com/acme/shop/pull/12", "https://github.com.evil.com/acme/shop/pull/12",
    "https://evil.com/github.com/acme/shop/pull/12", "https://user:pw@github.com/acme/shop/pull/12",
    "https://github.com:8443/acme/shop/pull/12", "https://github.com/acme/shop/issues/12",
    "https://github.com/acme/shop/pull/abc", "https://github.com/acme/shop/pull/12/../../x",
    "https://github.com/../shop/pull/1", "https://github.com/acme/../pull/1", "file:///etc/passwd", "", "not a url",
    "https://github.com/acme/shop/pull/1234567890123",
])
def test_parse_pr_url_rejects(url):
    with pytest.raises(ValueError):
        parse_pr_url(url)


# ---------------------------------------------------------------- the read-only guarantee (proposal 4.5)
def test_public_surface_is_read_only_plus_one_review_method():
    public = {n for n, v in inspect.getmembers(GitHubClient, callable) if not n.startswith("_")}
    assert public == set(GitHubClient.READ_METHODS) | set(GitHubClient.WRITE_METHODS) | {"close"}
    assert GitHubClient.WRITE_METHODS == ("post_review",)


def test_package_source_has_no_write_endpoints_or_approve_events():
    src = "\n".join(p.read_text() for p in Path(inspect.getsourcefile(pkg)).parent.glob("*.py"))
    assert not re.search(r"APPROVE|REQUEST_CHANGES|/merge|\.put\(|\.delete\(|\.patch\(|\"PUT\"|\"DELETE\"|\"PATCH\"", src)


@pytest.mark.parametrize("method,path", [
    ("DELETE", "/repos/a/b/pulls/1"), ("PUT", "/repos/a/b/pulls/1/merge"), ("PATCH", "/repos/a/b/pulls/1"),
    ("POST", "/repos/a/b/pulls/1/merge"), ("POST", "/repos/a/b/pulls/1/reviews/5/events"),
    ("POST", "/repos/a/b/issues/1/comments"), ("POST", "/repos/a/b/git/refs"), ("GET", "/user"), ("GET", "/orgs/x"),
])
def test_transport_blocks_everything_else(method, path):
    c, seen = make_client({})
    with pytest.raises(GitHubError) as e:
        c._request(method, path)
    assert e.value.kind == "blocked" and seen == []


def test_a_full_flow_only_touches_allowed_endpoints():
    z = fixture_zip()
    routes = {("GET", "/repos/acme/shop/pulls/5"): httpx.Response(200, json=pr_payload()),
              ("GET", "/repos/acme/shop/pulls/5/files"): httpx.Response(200, json=[]),
              ("GET", f"/repos/acme/shop/zipball/{HEAD}"): httpx.Response(200, content=z),
              ("POST", "/repos/acme/shop/pulls/5/reviews"): httpx.Response(200, json={"id": 9})}
    c, seen = make_client(routes)
    c.get_pull_request("acme", "shop", 5)
    c.list_pull_files("acme", "shop", 5)
    c.download_archive("acme", "shop", HEAD)
    c.post_review("acme", "shop", 5, commit_id=HEAD, body="hi")
    kinds = {(r.method, re.sub(r"\d+|[0-9a-f]{40}", "N", r.url.path)) for r in seen}
    assert kinds == {("GET", "/repos/acme/shop/pulls/N"), ("GET", "/repos/acme/shop/pulls/N/files"),
                     ("GET", "/repos/acme/shop/zipball/N"), ("POST", "/repos/acme/shop/pulls/N/reviews")}


# ---------------------------------------------------------------- post_review
def _review_client():
    holder = {}

    def handler(req):
        holder["req"] = req
        return httpx.Response(200, json={"id": 77, "html_url": "https://github.com/acme/shop/pull/5#r77"})

    c, seen = make_client({("POST", "/repos/acme/shop/pulls/5/reviews"): handler})
    return c, holder, seen


def test_review_is_always_a_comment_and_has_no_other_fields():
    c, h, _ = _review_client()
    res = c.post_review("acme", "shop", 5, commit_id=HEAD, body="summary",
                        comments=[ReviewComment(path="app/a.py", line=3, body="check ownership")])
    payload = json.loads(h["req"].content)
    assert payload["event"] == "COMMENT" and set(payload) == {"commit_id", "body", "event", "comments"}
    assert payload["comments"] == [{"path": "app/a.py", "line": 3, "side": "RIGHT", "body": "check ownership"}]
    assert (res.id, res.url) == (77, "https://github.com/acme/shop/pull/5#r77")


def test_review_without_inline_comments_omits_the_field():
    c, h, _ = _review_client()
    c.post_review("acme", "shop", 5, commit_id=HEAD, body="summary")
    assert "comments" not in json.loads(h["req"].content)


def test_review_text_is_defanged_and_capped():
    c, h, _ = _review_client()
    c.post_review("acme", "shop", 5, commit_id=HEAD, body="ping @octocat and @org/team " + "x" * 70_000,
                  comments=[ReviewComment(path="a.py", line=1, body="@alice fix this, mail a@b.c")])
    p = json.loads(h["req"].content)
    assert "@octocat" not in p["body"] and "@\u200boctocat" in p["body"] and len(p["body"]) <= 60_000
    assert p["comments"][0]["body"] == "@\u200balice fix this, mail a@\u200bb.c" or "@alice" not in p["comments"][0]["body"]


def test_review_input_validation():
    c, _, seen = _review_client()
    with pytest.raises(ValueError):
        c.post_review("acme", "shop", 5, commit_id="HEAD", body="x")
    with pytest.raises(ValueError):
        c.post_review("acme", "shop", 5, commit_id=HEAD, body="x",
                      comments=[ReviewComment(path="a.py", line=1, body="x")] * 31)
    with pytest.raises(ValueError):
        c.post_review("../x", "shop", 5, commit_id=HEAD, body="x")
    assert seen == []


def test_post_is_never_retried():
    c, seen = make_client({("POST", "/repos/acme/shop/pulls/5/reviews"): httpx.Response(500)})
    with pytest.raises(GitHubError) as e:
        c.post_review("acme", "shop", 5, commit_id=HEAD, body="x")
    assert e.value.status == 500 and len(seen) == 1


def test_post_network_error_warns_review_may_exist():
    def boom(req):
        raise httpx.ConnectError("down")
    c, seen = make_client({("POST", "/repos/acme/shop/pulls/5/reviews"): boom})
    with pytest.raises(GitHubError, match="may or may not"):
        c.post_review("acme", "shop", 5, commit_id=HEAD, body="x")
    assert len(seen) == 1


def test_invalid_inline_line_is_a_422_not_a_silent_success():
    c, _ = make_client({("POST", "/repos/acme/shop/pulls/5/reviews"): httpx.Response(422, json={"message": "bad line"})})
    with pytest.raises(GitHubError) as e:
        c.post_review("acme", "shop", 5, commit_id=HEAD, body="x", comments=[ReviewComment(path="a.py", line=99, body="x")])
    assert e.value.status == 422


# ---------------------------------------------------------------- reads
def test_get_pull_request_parses_and_caps_untrusted_text():
    c, seen = make_client({("GET", "/repos/acme/shop/pulls/5"): httpx.Response(200, json=pr_payload(body="B" * 9000))})
    pr = c.get_pull_request("acme", "shop", 5)
    assert (pr.head_sha, pr.base_sha, pr.head_repo, pr.author, pr.base_ref) == (HEAD, BASE, "fork/repo", "dev", "main")
    assert len(pr.body) == 5000
    h = seen[0].headers
    assert h["authorization"] == f"Bearer {SECRET}" and h["accept"] == "application/vnd.github+json"


def test_get_pull_request_rejects_bad_payload():
    c, _ = make_client({("GET", "/repos/acme/shop/pulls/5"): httpx.Response(200, json=pr_payload(head={"sha": "nope"}))})
    with pytest.raises(GitHubError) as e:
        c.get_pull_request("acme", "shop", 5)
    assert e.value.kind == "bad_response"


def _files_handler(n):
    def h(req):
        page, per = int(req.url.params["page"]), int(req.url.params["per_page"])
        rows = [{"filename": f"app/f{i}.py", "status": "modified", "additions": 1, "deletions": 0, "patch": "@@ -1 +1 @@\n+x"}
                for i in range(n)][(page - 1) * per: page * per]
        return httpx.Response(200, json=rows)
    return h


@pytest.mark.parametrize("n,expected_len,truncated", [(0, 0, False), (99, 99, False), (250, 250, False),
                                                      (300, 300, False), (350, 300, True)])
def test_list_pull_files_pagination_and_cap(n, expected_len, truncated):
    c, _ = make_client({("GET", "/repos/acme/shop/pulls/5/files"): _files_handler(n)})
    files, trunc = c.list_pull_files("acme", "shop", 5, max_files=300)
    assert (len(files), trunc) == (expected_len, truncated)


def test_get_file_raw_media_type_missing_and_path_safety():
    c, seen = make_client({("GET", "/repos/acme/shop/contents/app/my file.py"): httpx.Response(200, content=b"x = 1\n")})
    assert c.get_file("acme", "shop", "app/my file.py", HEAD) == "x = 1\n"
    assert seen[0].headers["accept"] == "application/vnd.github.raw+json" and "my%20file.py" in seen[0].url.raw_path.decode()
    assert c.get_file("acme", "shop", "app/gone.py", HEAD) is None
    for bad in ("../secret", "/etc/passwd", ""):
        with pytest.raises(ValueError):
            c.get_file("acme", "shop", bad, HEAD)
    with pytest.raises(ValueError):
        c.get_file("acme", "shop", "a.py", "../../x")


def test_get_file_size_cap(monkeypatch):
    monkeypatch.setattr(client_mod, "MAX_FILE_BYTES", 10)
    c, _ = make_client({("GET", "/repos/acme/shop/contents/a.py"): httpx.Response(200, content=b"x" * 50)})
    with pytest.raises(GitHubError) as e:
        c.get_file("acme", "shop", "a.py", HEAD)
    assert e.value.kind == "too_large"


# ---------------------------------------------------------------- errors and retries
@pytest.mark.parametrize("resp,exc", [
    (httpx.Response(401), AuthError), (httpx.Response(403), AuthError), (httpx.Response(404), NotFound),
    (httpx.Response(403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1700000000"}), RateLimited),
    (httpx.Response(429), RateLimited), (httpx.Response(422), GitHubError), (httpx.Response(418), GitHubError),
])
def test_error_mapping(resp, exc):
    c, _ = make_client({("GET", "/repos/acme/shop/pulls/5"): resp})
    with pytest.raises(exc) as e:
        c.get_pull_request("acme", "shop", 5)
    assert e.value.status == resp.status_code


def test_rate_limit_carries_reset_time():
    c, _ = make_client({("GET", "/repos/a/b/pulls/1"): httpx.Response(403, headers={"x-ratelimit-remaining": "0", "x-ratelimit-reset": "1700000000"})})
    with pytest.raises(RateLimited) as e:
        c.get_pull_request("a", "b", 1)
    assert e.value.reset_at == 1700000000


def test_errors_never_leak_response_bodies_or_tokens():
    leak = httpx.Response(500, json={"message": f"debug {SECRET} password=hunter2"}, headers={"x-secret": SECRET})
    c, _ = make_client({("GET", "/repos/acme/shop/pulls/5"): leak})
    with pytest.raises(GitHubError) as e:
        c.get_pull_request("acme", "shop", 5)
    text = str(e.value) + repr(e.value) + repr(c) + repr(StaticTokenProvider(SECRET))
    assert SECRET not in text and "hunter2" not in text


def test_get_retries_server_errors_then_succeeds():
    calls = []

    def flaky(req):
        calls.append(1)
        return httpx.Response(502) if len(calls) < 3 else httpx.Response(200, json=pr_payload())
    c, seen = make_client({("GET", "/repos/acme/shop/pulls/5"): flaky})
    assert c.get_pull_request("acme", "shop", 5).head_sha == HEAD and len(seen) == 3


def test_get_gives_up_after_max_attempts():
    c, seen = make_client({("GET", "/repos/acme/shop/pulls/5"): httpx.Response(503)})
    with pytest.raises(GitHubError) as e:
        c.get_pull_request("acme", "shop", 5)
    assert e.value.status == 503 and len(seen) == 3


def test_client_errors_are_not_retried():
    c, seen = make_client({("GET", "/repos/acme/shop/pulls/5"): httpx.Response(404)})
    with pytest.raises(NotFound):
        c.get_pull_request("acme", "shop", 5)
    assert len(seen) == 1


def test_network_errors_become_github_errors():
    def boom(req):
        raise httpx.ConnectTimeout("slow")
    c, seen = make_client({("GET", "/repos/acme/shop/pulls/5"): boom})
    with pytest.raises(GitHubError) as e:
        c.get_pull_request("acme", "shop", 5)
    assert e.value.status == 0 and e.value.kind == "network" and len(seen) == 3


# ---------------------------------------------------------------- archive download
def test_archive_redirect_does_not_forward_the_token():
    routes = {("GET", f"/repos/acme/shop/zipball/{HEAD}"):
              httpx.Response(302, headers={"location": "https://codeload.github.com/acme/shop/legacy.zip/abc"}),
              ("GET", "/acme/shop/legacy.zip/abc"): httpx.Response(200, content=b"PK-bytes")}
    c, seen = make_client(routes)
    assert c.download_archive("acme", "shop", HEAD) == b"PK-bytes"
    assert seen[0].headers["authorization"] == f"Bearer {SECRET}"
    assert "authorization" not in seen[1].headers and seen[1].url.host == "codeload.github.com"


def test_archive_size_cap(monkeypatch):
    monkeypatch.setattr(client_mod, "MAX_ARCHIVE_BYTES", 100)
    c, _ = make_client({("GET", f"/repos/acme/shop/zipball/{HEAD}"): httpx.Response(200, content=b"x" * 500)})
    with pytest.raises(GitHubError) as e:
        c.download_archive("acme", "shop", HEAD)
    assert e.value.kind == "too_large"


# ---------------------------------------------------------------- source / archive extraction
def _zip(entries: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for name, text in entries.items():
            z.writestr(name, text)
    return buf.getvalue()


def test_extract_keeps_only_safe_python_files():
    data = _zip({"o-r-abc/app/a.py": "x = 1\n", "o-r-abc/README.md": "hi", "o-r-abc/venv/lib/x.py": "y = 2\n",
                 "o-r-abc/node_modules/p/z.py": "z", "o-r-abc/pkg/__init__.py": "", "x/../evil.py": "e = 1",
                 "o-r-abc/a/__pycache__/b.py": "b"})
    files, skipped = extract_python_files(data)
    assert set(files) == {"app/a.py", "pkg/__init__.py"}
    assert any(r == "unsafe path" for _, r in skipped)


def test_extract_limits():
    data = _zip({f"r/f{i}.py": "x = 1\n" for i in range(5)} | {"r/big.py": "x" * 500})
    files, skipped = extract_python_files(data, max_files=3)
    assert len(files) == 3 and {r for _, r in skipped} == {"file count limit reached"}
    files, skipped = extract_python_files(data, max_file_bytes=100)
    assert len(files) == 5 and skipped == [("big.py", "too large to read")]
    files2, _ = extract_python_files(data, max_total_bytes=12)
    assert len(files2) == 2                                   # 6 bytes each, third would exceed the total


def test_extract_rejects_non_zip():
    with pytest.raises(ValueError):
        extract_python_files(b"this is not a zip")


def test_github_source_reads_archive_once_and_other_files_on_demand():
    routes = {("GET", f"/repos/acme/shop/zipball/{HEAD}"): httpx.Response(200, content=fixture_zip()),
              ("GET", "/repos/acme/shop/contents/pyproject.toml"): httpx.Response(200, content=b"[project]")}
    c, seen = make_client(routes)
    src = GitHubSource(c, "acme", "shop", HEAD)
    assert "app/deps.py" in src.list_python_files() and src.read("app/helpers.py").startswith("def is_owner")
    assert src.read("app/not_there.py") is None
    assert src.read("pyproject.toml") == "[project]" and src.read("pyproject.toml") == "[project]"
    assert sum("zipball" in r.url.path for r in seen) == 1 and sum("contents" in r.url.path for r in seen) == 1
    with pytest.raises(ValueError):
        src.read("../x.py")


# ---------------------------------------------------------------- pull request task + F2 integration
PATCH = "@@ -10,3 +10,5 @@ def x\n context\n+added1\n+added2\n-removed\n context2\n\\ No newline at end of file\n@@ -40 +42 @@\n-old\n+new"


def test_commentable_lines_and_filtering():
    assert commentable_lines(PATCH) == {10, 11, 12, 13, 42}
    assert commentable_lines("") == set() and commentable_lines(None) == set()
    cs = [ReviewComment(path="a.py", line=11, body="in diff"), ReviewComment(path="a.py", line=99, body="outside"),
          ReviewComment(path="other.py", line=11, body="other file"), ReviewComment(path="a.py", line=11, body="old side", side="LEFT")]
    inline, overflow = filter_commentable(cs, {"a.py": commentable_lines(PATCH)})
    assert [c.body for c in inline] == ["in diff"] and len(overflow) == 3


def test_load_pr_task_feeds_build_context_end_to_end():
    from securespec.context import build_context
    files = [{"filename": "app/routers/invoices.py", "status": "modified", "additions": 5, "deletions": 1, "patch": PATCH},
             {"filename": "app/routers/admin.py", "status": "added", "additions": 9, "deletions": 0},
             {"filename": "README.md", "status": "modified", "additions": 1, "deletions": 0, "patch": "@@ -1 +1 @@\n+x"},
             {"filename": "app/old.py", "status": "removed", "additions": 0, "deletions": 8}]
    routes = {("GET", "/repos/acme/shop/pulls/5"): httpx.Response(200, json=pr_payload()),
              ("GET", "/repos/acme/shop/pulls/5/files"): httpx.Response(200, json=files),
              ("GET", f"/repos/acme/shop/zipball/{HEAD}"): httpx.Response(200, content=fixture_zip())}
    c, _ = make_client(routes)
    task = load_pr_task(c, "https://github.com/acme/shop/pull/5")
    assert task.pr.head_sha == HEAD and task.removed == ["app/old.py"] and not task.files_truncated
    assert [(f.path, f.changed_lines) for f in task.changed][:2] == [("app/routers/invoices.py", 6), ("app/routers/admin.py", 9)]
    assert task.commentable["app/routers/invoices.py"] == {10, 11, 12, 13, 42} and "app/routers/admin.py" not in task.commentable

    ctx = build_context(task.source, task.changed, commit=task.pr.head_sha)
    b = ctx.bundle
    assert sorted(b.analysed) == ["app/routers/admin.py", "app/routers/invoices.py"]
    assert {n.path: n.reason for n in b.not_analysed} == {"README.md": "not a Python file"}
    admin = next(r for r in b.routes if r.function == "delete_invoice")
    assert [d.symbol for d in admin.inherited_dependencies] == ["require_admin"]          # found via main.py in the archive
    assert any(i.symbol == "get_current_user" for i in b.items) and b.unresolved == []


def test_load_pr_task_rejects_bad_urls_before_any_request():
    c, seen = make_client({})
    with pytest.raises(ValueError):
        load_pr_task(c, "https://evil.example/acme/shop/pull/5")
    assert seen == []


# ---------------------------------------------------------------- auth
def _rsa_pems():
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    priv = key.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    pub = key.public_key().public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
    return priv.decode(), pub.decode()


def test_static_provider_requires_a_token():
    for bad in ("", "   ", None):
        with pytest.raises(ValueError):
            StaticTokenProvider(bad)
    assert StaticTokenProvider(" tok \n").token() == "tok"


def test_app_provider_signs_a_short_lived_jwt_and_caches_the_installation_token():
    import jwt
    priv, pub = _rsa_pems()
    now = {"t": 1_795_000_000.0}                                    # a fixed clock
    expires = "2026-11-27T11:00:00Z"
    from datetime import datetime
    exp_ts = datetime.fromisoformat(expires.replace("Z", "+00:00")).timestamp()
    seen = []

    def handler(req):
        seen.append(req)
        return httpx.Response(201, json={"token": f"ghs_{len(seen)}", "expires_at": expires})

    p = AppTokenProvider("123", priv, 42, transport=httpx.MockTransport(handler), clock=lambda: now["t"])
    now["t"] = exp_ts - 3600
    assert p.token() == "ghs_1" and p.token() == "ghs_1" and len(seen) == 1          # cached
    req = seen[0]
    assert req.url.path == "/app/installations/42/access_tokens"
    claims = jwt.decode(req.headers["authorization"].split()[1], pub, algorithms=["RS256"], options={"verify_exp": False, "verify_iat": False})
    assert claims["iss"] == "123" and claims["exp"] - claims["iat"] <= 600 and claims["exp"] > now["t"]
    assert json.loads(req.content) == {"permissions": APP_PERMISSIONS} and set(APP_PERMISSIONS.values()) <= {"read", "write"}
    assert APP_PERMISSIONS["contents"] == "read"                                      # no contents write, ever
    now["t"] = exp_ts - 30                                                            # inside the refresh margin
    assert p.token() == "ghs_2" and len(seen) == 2


def test_app_provider_failure_reports_status_only():
    priv, _ = _rsa_pems()
    p = AppTokenProvider("1", priv, 2, transport=httpx.MockTransport(lambda r: httpx.Response(401, json={"message": priv})))
    with pytest.raises(RuntimeError) as e:
        p.token()
    assert "401" in str(e.value) and "PRIVATE" not in str(e.value) and priv not in str(e.value)
    assert priv not in repr(p)


def test_build_token_provider_prefers_app_then_pat(tmp_path):
    from pydantic import SecretStr
    priv, _ = _rsa_pems()
    key = tmp_path / "app.pem"
    key.write_text(priv)

    class S:
        github_token = SecretStr("pat123")
        github_app_id = "9"
        github_private_key_path = str(key)

    assert isinstance(build_token_provider(S(), installation_id=5), AppTokenProvider)
    assert build_token_provider(S()).token() == "pat123"                    # no installation id: fall back to the PAT

    class OnlyPat:
        github_token = SecretStr("pat456")

    assert build_token_provider(OnlyPat()).token() == "pat456"

    class Nothing:
        github_token = SecretStr("")

    with pytest.raises(ValueError):
        build_token_provider(Nothing())


# ---------------------------------------------------------------- webhook
def _sig(secret, body):
    return "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()


def test_webhook_signature():
    body = b'{"action":"opened"}'
    assert verify_webhook_signature("s3cret", body, _sig(b"s3cret", body))
    assert verify_webhook_signature(b"s3cret", body, _sig(b"s3cret", body))
    assert not verify_webhook_signature("s3cret", body + b" ", _sig(b"s3cret", body))          # tampered body
    assert not verify_webhook_signature("other", body, _sig(b"s3cret", body))                  # wrong secret
    assert not verify_webhook_signature("s3cret", body, None)
    assert not verify_webhook_signature("s3cret", body, "")
    assert not verify_webhook_signature("s3cret", body, hmac.new(b"s3cret", body, hashlib.sha256).hexdigest())  # no prefix
    assert not verify_webhook_signature("", body, _sig(b"", body))                              # empty secret never validates


def test_installation_id_from_text():
    from securespec.github_client import installation_id_from
    assert installation_id_from("12345") == 12345 and installation_id_from(" 7 ") == 7
    assert installation_id_from("") is None and installation_id_from("abc") is None and installation_id_from("0") is None
    assert installation_id_from(None) is None and installation_id_from("-3") is None


# ---------------------------------------------------------------- real GitHub answers are gzip-compressed
# Regression: _request read the body with iter_bytes() (which already decompresses it) and then built a new httpx.Response from the
# ORIGINAL headers, including "Content-Encoding: gzip", so httpx decompressed the plain bytes a second time and every real call
# failed with "DecodingError: Error -3 while decompressing data: incorrect header check". The mocks above had no such header.
def gz_response(status: int, body: bytes, content_type: str = "application/json") -> httpx.Response:
    import gzip
    return httpx.Response(status, content=gzip.compress(body), headers={"Content-Encoding": "gzip", "Content-Type": content_type})


def gz_json(obj, status: int = 200) -> httpx.Response:
    return gz_response(status, json.dumps(obj).encode("utf-8"))


def test_get_pull_request_reads_a_gzip_response():
    c, _ = make_client({("GET", "/repos/acme/shop/pulls/7"): gz_json(pr_payload())})
    pr = c.get_pull_request("acme", "shop", 7)
    assert pr.title == "Add invoices" and pr.head_sha == HEAD


def test_list_pull_files_reads_a_gzip_response():
    files = [{"filename": "app/main.py", "status": "added", "additions": 20, "deletions": 0, "patch": "@@ -0,0 +1 @@\n+x = 1"}]
    c, _ = make_client({("GET", "/repos/acme/shop/pulls/7/files"): gz_json(files)})
    got, truncated = c.list_pull_files("acme", "shop", 7)
    assert [f.path for f in got] == ["app/main.py"] and truncated is False


def test_get_file_reads_a_gzip_response_and_keeps_non_ascii_text():
    text = "x = 'häß'\n" * 50
    c, _ = make_client({("GET", "/repos/acme/shop/contents/app/main.py"): gz_response(200, text.encode("utf-8"), "text/plain")})
    assert c.get_file("acme", "shop", "app/main.py", HEAD) == text


def test_download_archive_reads_a_gzip_response_byte_for_byte():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("repo-1/app/main.py", "x = 1\n")
    c, _ = make_client({("GET", f"/repos/acme/shop/zipball/{HEAD}"): gz_response(200, buf.getvalue(), "application/zip")})
    assert c.download_archive("acme", "shop", HEAD) == buf.getvalue()


def test_post_review_reads_a_gzip_response():
    c, seen = make_client({("POST", "/repos/acme/shop/pulls/7/reviews"): gz_json({"id": 99, "html_url": "https://github.com/acme/shop/pull/7#r"}, 200)})
    r = c.post_review("acme", "shop", 7, commit_id=HEAD, body="summary")
    assert r.id == 99 and r.url.endswith("#r") and len(seen) == 1                      # still exactly one POST


def test_the_size_limit_counts_decompressed_bytes_not_compressed_ones():
    """A small gzip body that expands past the limit must still be refused (the limit is on what the code would read)."""
    big = b"a" * (client_mod.MAX_FILE_BYTES + 1)
    c, _ = make_client({("GET", "/repos/acme/shop/contents/big.py"): gz_response(200, big, "text/plain")})
    with pytest.raises(GitHubError) as e:
        c.get_file("acme", "shop", "big.py", HEAD)
    assert e.value.kind == "too_large"


def test_a_plain_response_without_content_encoding_still_works():
    c, _ = make_client({("GET", "/repos/acme/shop/pulls/7"): httpx.Response(200, json=pr_payload())})
    assert c.get_pull_request("acme", "shop", 7).number == 7


def test_the_rebuilt_response_never_carries_a_content_encoding_for_decoded_bytes():
    c, _ = make_client({("GET", "/repos/acme/shop/pulls/7"): gz_json(pr_payload())})
    resp = c._request("GET", "/repos/acme/shop/pulls/7")
    assert "content-encoding" not in resp.headers and resp.json()["title"] == "Add invoices"
