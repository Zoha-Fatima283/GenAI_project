# GitHub client (F6, read side + comment-only review)

Package: `securespec/github_client/`. Tests: `tests/test_github_client.py` (offline, `httpx.MockTransport`).

```python
from securespec.github_client import GitHubClient, build_token_provider, load_pr_task, ReviewComment, filter_commentable
from securespec.context import build_context
from securespec.config import settings

client = GitHubClient(build_token_provider(settings))              # PAT now, GitHub App later
task = load_pr_task(client, "https://github.com/owner/repo/pull/12")
ctx = build_context(task.source, task.changed, commit=task.pr.head_sha, assumptions=run.assumptions)
inline, overflow = filter_commentable(comments, task.commentable)   # GitHub rejects the WHOLE review if one line is outside the diff
client.post_review(task.pr.owner, task.pr.repo, task.pr.number, commit_id=task.pr.head_sha,
                   body=summary_including_overflow, comments=inline)
```

## Guarantees (each has a test)
- HTTP is limited to `GET /repos/...` and one `POST /repos/{o}/{r}/pulls/{n}/reviews`; anything else raises before a request is made.
- `post_review` always sends `event=COMMENT`. There is no parameter to change it, and no approve, merge or contents-write code in the package.
- POST is never retried (it could duplicate a review). GET retries 5xx and network errors up to 3 times.
- Errors carry a status code and fixed text only: no response bodies, headers or tokens. `repr()` of client and providers hides secrets.
- PR URLs are user input: only `https://github.com/<owner>/<repo>/pull/<n>` is accepted.
- Review text comes from untrusted code and model output: `@mentions` are defanged, bodies are length-capped, at most 30 inline comments.
- The repository is fetched as ONE zip at the PR head SHA (not one API call per file). The `Authorization` header is not forwarded on the redirect to codeload. Archive, per-file and total sizes are capped.
- Changed non-Python files are rejected by `build_context` before any read, so a changed `.env` is never fetched.

## Using a PAT now (proposal 4.5, early development)
Fine-grained token on the test repository only: Contents read, Metadata read, Pull requests read and write. Put it in `.env` as `GITHUB_TOKEN`.

## Known limits / not validated yet
- Response shapes for pull requests and files follow GitHub's documented fields and were not checked against live responses (the unauthenticated rate limit was exhausted). The archive layout WAS checked against a real GitHub archive. The first run with a real PAT should be treated as the live check.
- Fork pull requests are read from the base repository at the head SHA. This relies on GitHub exposing PR commits there; confirm with a fork PR.
- Pull requests with more than 300 files set `PRTask.files_truncated`; the report must say the rest were not analysed.
- Webhook event parsing and the FastAPI endpoint come with the service. Only `verify_webhook_signature` exists so far.
