"""Records returned by the GitHub client. Pull request title and body are untrusted text."""
from typing import Literal, Optional

from pydantic import BaseModel, Field


class PullRequest(BaseModel):
    owner: str
    repo: str
    number: int
    title: str = ""                 # untrusted: pass to a model only as delimited data
    body: str = ""                  # untrusted, capped
    state: str = "open"
    draft: bool = False
    head_sha: str
    base_sha: str
    base_ref: str = ""
    head_repo: Optional[str] = None  # "owner/name" of the fork or branch repo
    author: Optional[str] = None
    changed_files: int = 0
    additions: int = 0
    deletions: int = 0


class PRFile(BaseModel):
    path: str
    status: str                     # added | modified | removed | renamed | ...
    additions: int = 0
    deletions: int = 0
    patch: Optional[str] = None     # GitHub omits it for large or binary files
    previous_path: Optional[str] = None


class ReviewComment(BaseModel):
    path: str
    line: int = Field(ge=1)
    body: str
    side: Literal["RIGHT", "LEFT"] = "RIGHT"


class ReviewResult(BaseModel):
    id: int
    url: Optional[str] = None
