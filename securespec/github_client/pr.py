"""Pull request helpers: load a pull request for analysis, and decide which lines can take inline comments."""
import re
from collections.abc import Sequence
from dataclasses import dataclass

from securespec.context.models import ChangedFile
from securespec.github_client.client import GitHubClient, parse_pr_url
from securespec.github_client.models import PullRequest, ReviewComment
from securespec.github_client.source import GitHubSource

_HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@")


@dataclass
class PRTask:
    pr: PullRequest
    changed: list[ChangedFile]          # input for securespec.context.build_context
    removed: list[str]                  # deleted files: nothing to analyse
    files_truncated: bool               # the pull request has more files than were fetched
    source: GitHubSource                # the repository at the pull request head commit
    commentable: dict[str, set[int]]    # path -> new-file lines that GitHub accepts inline comments on


def commentable_lines(patch: str) -> set[int]:
    """New-file line numbers visible in a unified diff (added and context lines). GitHub rejects
    the whole review if one inline comment points anywhere else."""
    lines: set[int] = set()
    n = 0
    in_hunk = False
    for row in (patch or "").splitlines():
        m = _HUNK.match(row)
        if m:
            n, in_hunk = int(m.group(1)), True
        elif in_hunk and row.startswith(("+", " ")):
            lines.add(n)
            n += 1
        elif in_hunk and row.startswith("\\"):
            continue                                            # "\ No newline at end of file"
    return lines


def filter_commentable(comments: Sequence[ReviewComment], commentable: dict[str, set[int]]
                       ) -> tuple[list[ReviewComment], list[ReviewComment]]:
    """(inline, overflow). Overflow comments should be added to the review body instead of being dropped."""
    inline, overflow = [], []
    for c in comments:
        (inline if c.side == "RIGHT" and c.line in commentable.get(c.path, set()) else overflow).append(c)
    return inline, overflow


def load_pr_task(client: GitHubClient, pr_url: str, max_files: int = 300) -> PRTask:
    owner, repo, number = parse_pr_url(pr_url)
    pr = client.get_pull_request(owner, repo, number)
    files, truncated = client.list_pull_files(owner, repo, number, max_files=max_files)
    changed = [ChangedFile(path=f.path, changed_lines=f.additions + f.deletions) for f in files if f.status != "removed"]
    removed = [f.path for f in files if f.status == "removed"]
    commentable = {f.path: commentable_lines(f.patch) for f in files if f.patch and f.status != "removed"}
    # Fork pull requests: the head commit is reachable from the base repository, so everything is read there.
    return PRTask(pr, changed, removed, truncated, GitHubSource(client, owner, repo, pr.head_sha), commentable)
