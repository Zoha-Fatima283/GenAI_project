"""GitHub REST client for Ship It?.

Safety by construction (proposal 4.5, tested in tests/test_github_client.py):
  * the only HTTP methods are GET, and one POST to /pulls/{n}/reviews;
  * that POST always sends event=COMMENT: no approve, no request-changes, no merge;
  * there is no method that writes contents, branches or issues;
  * errors carry a status code and a fixed description, never response bodies, headers or tokens.
"""
import re
import time
from collections.abc import Callable, Sequence
from urllib.parse import quote, urlsplit

import httpx

from securespec.context.sources import PathError, norm_path
from securespec.github_client.auth import TokenProvider
from securespec.github_client.models import PRFile, PullRequest, ReviewComment, ReviewResult

API_URL = "https://api.github.com"
REVIEW_EVENT = "COMMENT"                     # the only review event this module can send
MAX_REVIEW_COMMENTS = 30
MAX_REVIEW_BODY = 60_000
MAX_COMMENT_BODY = 8_000
MAX_PR_BODY = 5_000
MAX_FILE_BYTES = 1_000_000
MAX_ARCHIVE_BYTES = 25 * 1024 * 1024
DEFAULT_MAX_PR_FILES = 300

_NAME = re.compile(r"[A-Za-z0-9_.-]{1,100}")
_SHA = re.compile(r"[0-9a-f]{40}")
_REF = re.compile(r"[A-Za-z0-9_./-]{1,200}")
_PR_PATH = re.compile(r"/(?P<owner>[A-Za-z0-9_.-]{1,100})/(?P<repo>[A-Za-z0-9_.-]{1,100})/pull/(?P<num>\d{1,9})"
                      r"(?:/(?:files|commits|checks))?/?")
_REVIEW_PATH = re.compile(r"/repos/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+/pulls/\d+/reviews")
_MENTION = re.compile(r"@(?=[A-Za-z0-9_])")


class GitHubError(Exception):
    """status is the HTTP status (0 for network errors). The message is fixed text, never a response body."""

    def __init__(self, status: int, kind: str, message: str):
        super().__init__(f"GitHub API error {status} ({kind}): {message}")
        self.status, self.kind = status, kind


class NotFound(GitHubError):
    pass


class AuthError(GitHubError):
    pass


class RateLimited(GitHubError):
    def __init__(self, status: int, reset_at: int | None = None):
        super().__init__(status, "rate_limited", "GitHub rate limit reached; retry later")
        self.reset_at = reset_at


def parse_pr_url(url: str) -> tuple[str, str, int]:
    """Accept only https://github.com/<owner>/<repo>/pull/<n>. The URL is user input, so nothing else gets through."""
    try:
        u = urlsplit((url or "").strip())
        port = u.port
    except ValueError:
        raise ValueError("not a valid URL")
    if u.scheme != "https" or u.hostname not in {"github.com", "www.github.com"} or port or u.username or u.password:
        raise ValueError("only https://github.com pull request URLs are accepted")
    m = _PR_PATH.fullmatch(u.path)
    if not m or m["owner"] in {".", ".."} or m["repo"] in {".", ".."}:
        raise ValueError("not a pull request URL (expected https://github.com/<owner>/<repo>/pull/<number>)")
    return m["owner"], m["repo"], int(m["num"])


def _check_repo(owner: str, repo: str) -> None:
    if not (_NAME.fullmatch(owner) and _NAME.fullmatch(repo)) or owner in {".", ".."} or repo in {".", ".."}:
        raise ValueError("invalid repository name")


def _check_sha(sha: str) -> str:
    if not isinstance(sha, str) or not _SHA.fullmatch(sha):
        raise ValueError("a full 40-character commit SHA is required")
    return sha


def defang(text: str, limit: int) -> str:
    """Review text is derived from untrusted code and model output: stop it from pinging people."""
    text = _MENTION.sub("@\u200b", text or "")
    return text if len(text) <= limit else text[:limit - 40].rstrip() + "\n\n[truncated by Ship It?]"


class GitHubClient:
    READ_METHODS = ("get_pull_request", "list_pull_files", "get_file", "download_archive")
    WRITE_METHODS = ("post_review",)

    def __init__(self, tokens: TokenProvider, *, base_url: str = API_URL, timeout: float = 20.0,
                 max_attempts: int = 3, transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep):
        self._tokens = tokens
        self._base = base_url.rstrip("/")
        self._max_attempts = max(1, max_attempts)
        self._sleep = sleep
        self._http = httpx.Client(timeout=timeout, transport=transport)

    def __repr__(self) -> str:
        return f"GitHubClient(base_url={self._base!r})"          # never includes the token

    def close(self) -> None:
        self._http.close()

    # ------------------------------------------------------------ transport
    @staticmethod
    def _allowed(method: str, path: str) -> bool:
        if method == "GET":
            return path.startswith("/repos/")
        return method == "POST" and _REVIEW_PATH.fullmatch(path) is not None

    def _headers(self, accept: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {self._tokens.token()}", "Accept": accept,
                "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "ship-it-security-review"}

    @staticmethod
    def _raise_for(resp: httpx.Response) -> None:
        s = resp.status_code
        if s < 400:
            return
        if s in (403, 429) and (resp.headers.get("x-ratelimit-remaining") == "0" or "retry-after" in resp.headers or s == 429):
            reset = resp.headers.get("x-ratelimit-reset")
            raise RateLimited(s, int(reset) if reset and reset.isdigit() else None)
        if s == 401:
            raise AuthError(s, "unauthorized", "the GitHub token is missing, expired or revoked")
        if s == 403:
            raise AuthError(s, "forbidden", "the token lacks permission for this repository or action")
        if s == 404:
            raise NotFound(s, "not_found", "not found, or the token has no access to it")
        if s == 422:
            raise GitHubError(s, "unprocessable", "GitHub rejected the request (for example a comment on a line outside the diff)")
        raise GitHubError(s, "server_error" if s >= 500 else "error", "unexpected response from GitHub")

    def _request(self, method: str, path: str, *, params: dict | None = None, json: dict | None = None,
                 accept: str = "application/vnd.github+json", stream_limit: int | None = None,
                 follow_redirects: bool = False) -> httpx.Response:
        if not self._allowed(method, path):
            raise GitHubError(0, "blocked", f"{method} {path.split('?')[0]} is not allowed by this client")
        attempts = self._max_attempts if method == "GET" else 1          # never retry a POST: it could duplicate a review
        for attempt in range(attempts):
            last = attempt == attempts - 1
            try:
                with self._http.stream(method, self._base + path, params=params, json=json,
                                       headers=self._headers(accept), follow_redirects=follow_redirects) as resp:
                    if resp.status_code >= 500 and not last:
                        self._sleep(0.5 * 2 ** attempt)
                        continue
                    if resp.status_code < 400:
                        data = bytearray()
                        for chunk in resp.iter_bytes():
                            data += chunk
                            if stream_limit and len(data) > stream_limit:
                                raise GitHubError(200, "too_large", f"response is larger than {stream_limit} bytes")
                        # iter_bytes() already decompressed the body, so the copy must not claim it is still encoded: keeping
                        # "Content-Encoding: gzip" made httpx decompress the plain bytes a second time (DecodingError on every real call).
                        headers = [(k, v) for k, v in resp.headers.multi_items()
                                   if k.lower() not in ("content-encoding", "content-length", "transfer-encoding")]
                        return httpx.Response(resp.status_code, headers=headers, content=bytes(data))
                    resp.read()
                    self._raise_for(resp)
            except httpx.TransportError:
                if last:
                    raise GitHubError(0, "network", "could not reach GitHub"
                                      + ("; the review may or may not have been posted" if method == "POST" else ""))
                self._sleep(0.5 * 2 ** attempt)
        raise GitHubError(0, "network", "could not reach GitHub")        # pragma: no cover

    @staticmethod
    def _json(resp: httpx.Response):
        try:
            return resp.json()
        except ValueError:
            raise GitHubError(resp.status_code, "bad_response", "GitHub returned a response that is not JSON")

    # ------------------------------------------------------------ read methods
    def get_pull_request(self, owner: str, repo: str, number: int) -> PullRequest:
        _check_repo(owner, repo)
        d = self._json(self._request("GET", f"/repos/{owner}/{repo}/pulls/{int(number)}"))
        try:
            head, base = d["head"], d["base"]
            return PullRequest(
                owner=owner, repo=repo, number=int(number), title=str(d.get("title") or ""),
                body=str(d.get("body") or "")[:MAX_PR_BODY], state=str(d.get("state") or "open"),
                draft=bool(d.get("draft")), head_sha=_check_sha(head["sha"]), base_sha=_check_sha(base["sha"]),
                base_ref=str(base.get("ref") or ""), head_repo=(head.get("repo") or {}).get("full_name"),
                author=(d.get("user") or {}).get("login"), changed_files=int(d.get("changed_files") or 0),
                additions=int(d.get("additions") or 0), deletions=int(d.get("deletions") or 0))
        except (KeyError, TypeError, ValueError):
            raise GitHubError(200, "bad_response", "unexpected pull request payload")

    def list_pull_files(self, owner: str, repo: str, number: int,
                        max_files: int = DEFAULT_MAX_PR_FILES) -> tuple[list[PRFile], bool]:
        """Files changed by the pull request. The bool is True when the pull request has more files than max_files."""
        _check_repo(owner, repo)
        files: list[PRFile] = []
        page = 1
        while len(files) <= max_files:
            data = self._json(self._request("GET", f"/repos/{owner}/{repo}/pulls/{int(number)}/files",
                                            params={"per_page": 100, "page": page}))
            if not isinstance(data, list) or not data:
                break
            for f in data:
                files.append(PRFile(path=str(f["filename"]), status=str(f.get("status", "modified")),
                                    additions=int(f.get("additions") or 0), deletions=int(f.get("deletions") or 0),
                                    patch=f.get("patch"), previous_path=f.get("previous_filename")))
            if len(data) < 100:
                break
            page += 1
        return files[:max_files], len(files) > max_files

    def get_file(self, owner: str, repo: str, path: str, ref: str) -> str | None:
        """Text of one file at a ref, or None when it does not exist there."""
        _check_repo(owner, repo)
        if not _REF.fullmatch(ref or "") or ".." in ref:
            raise ValueError("invalid ref")
        try:
            p = norm_path(path)
        except PathError as e:
            raise ValueError(str(e))
        try:
            resp = self._request("GET", f"/repos/{owner}/{repo}/contents/{quote(p, safe='/')}", params={"ref": ref},
                                 accept="application/vnd.github.raw+json", stream_limit=MAX_FILE_BYTES)
        except NotFound:
            return None
        return resp.content.decode("utf-8", errors="replace")

    def download_archive(self, owner: str, repo: str, ref: str) -> bytes:
        """The repository at `ref` as a zip, in ONE request. Redirects are followed; httpx drops the
        Authorization header when the redirect leaves api.github.com."""
        _check_repo(owner, repo)
        if not _REF.fullmatch(ref or "") or ".." in ref:
            raise ValueError("invalid ref")
        resp = self._request("GET", f"/repos/{owner}/{repo}/zipball/{ref}", accept="application/vnd.github+json",
                             stream_limit=MAX_ARCHIVE_BYTES, follow_redirects=True)
        return resp.content

    # ------------------------------------------------------------ the single write method
    def post_review(self, owner: str, repo: str, number: int, *, commit_id: str, body: str,
                    comments: Sequence[ReviewComment] = ()) -> ReviewResult:
        """Post a review with event COMMENT. It cannot approve, request changes or block a merge."""
        _check_repo(owner, repo)
        _check_sha(commit_id)
        if len(comments) > MAX_REVIEW_COMMENTS:
            raise ValueError(f"at most {MAX_REVIEW_COMMENTS} inline comments per review")
        payload: dict = {"commit_id": commit_id, "body": defang(body, MAX_REVIEW_BODY), "event": REVIEW_EVENT}
        if comments:
            payload["comments"] = [{"path": c.path, "line": c.line, "side": c.side,
                                    "body": defang(c.body, MAX_COMMENT_BODY)} for c in comments]
        d = self._json(self._request("POST", f"/repos/{owner}/{repo}/pulls/{int(number)}/reviews", json=payload))
        try:
            return ReviewResult(id=int(d["id"]), url=d.get("html_url"))
        except (KeyError, TypeError, ValueError):
            raise GitHubError(200, "bad_response", "unexpected review payload")
