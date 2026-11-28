"""Shared fake-GitHub helpers for the service tests."""
import io
import zipfile
from pathlib import Path

import httpx

from securespec.github_client import GitHubClient, StaticTokenProvider

HEAD, BASE = "a" * 40, "b" * 40
FIXTURE = Path(__file__).parent / "fixtures" / "idor_app"


def pr_payload():
    return {"title": "Add invoices", "body": "x", "state": "open", "draft": False, "changed_files": 2, "additions": 10,
            "deletions": 2, "user": {"login": "dev"}, "head": {"sha": HEAD, "repo": {"full_name": "acme/shop"}},
            "base": {"sha": BASE, "ref": "main"}}


def fixture_zip() -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        for p in sorted(FIXTURE.rglob("*.py")):
            z.writestr(f"acme-shop-aaaaaaa/{p.relative_to(FIXTURE).as_posix()}", p.read_text())
    return buf.getvalue()


def fake_github(routes):
    def handler(req):
        h = routes.get((req.method, req.url.path))
        return httpx.Response(404, json={"message": "Not Found"}) if h is None else h
    return GitHubClient(StaticTokenProvider("ghp_x"), transport=httpx.MockTransport(handler), sleep=lambda s: None)


def pr_routes(files=None):
    files = files if files is not None else [
        {"filename": "app/routers/invoices.py", "status": "modified", "additions": 5, "deletions": 1},
        {"filename": "README.md", "status": "modified", "additions": 1, "deletions": 0}]
    return {("GET", "/repos/acme/shop/pulls/5"): httpx.Response(200, json=pr_payload()),
            ("GET", "/repos/acme/shop/pulls/5/files"): httpx.Response(200, json=files),
            ("GET", f"/repos/acme/shop/zipball/{HEAD}"): httpx.Response(200, content=fixture_zip())}
