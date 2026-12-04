"""Authoring framework for the verification TEST split.

Every complete task is ONE template with the security control swapped, so the vulnerable and the secure variant differ
only in the control under test. Every task carries an exploit and a benign request that tests/test_benchmark_exploits.py
runs against both variants with the FastAPI test client: the exploit must succeed on the vulnerable variant and fail on
the secure one, and the benign request must work on both. That is how a label is confirmed (proposal, Section 7).

Incomplete items cannot run (the decisive control is deliberately outside the files), so they have no exploit; they are
checked structurally instead (the missing module is really absent and not installed).

These items were DRAFTED BY AN AI ASSISTANT. The truth labels are therefore proposals: two team members must label every
item independently and the third resolves disagreements before the split is frozen (benchmark/verification/README.md).
"""
import re
from collections.abc import Callable
from dataclasses import dataclass, field

HEADERS = {
    "alice": {"Authorization": "Bearer tok-alice"},
    "bob": {"Authorization": "Bearer tok-bob"},
    "mia": {"Authorization": "Bearer tok-mia"},
    "sam": {"Authorization": "Bearer tok-sam"},
    "admin": {"Authorization": "Bearer tok-admin"},
}

_TOKENS = '''TOKENS = {
    "tok-alice": {"id": 1, "role": "user"},
    "tok-bob": {"id": 2, "role": "user"},
    "tok-mia": {"id": 3, "role": "manager"},
    "tok-sam": {"id": 4, "role": "support"},
    "tok-admin": {"id": 9, "role": "admin"},
}


def get_current_user(authorization: str = Header(default="")):
    user = TOKENS.get(authorization.removeprefix("Bearer ").strip())
    if user is None:
        raise HTTPException(status_code=401, detail="not authenticated")
    return user
'''

# single-file apps: app, token table and get_current_user live at the top of app/main.py
SINGLE_HEAD = "from fastapi import Depends, FastAPI, Header, HTTPException\n"
SINGLE_AUTH = "\napp = FastAPI()\n\n" + _TOKENS

# multi-file apps: app/auth.py holds the same table
AUTH_PY = "from fastapi import Header, HTTPException\n\n" + _TOKENS


def fill(template: str, **blocks: str) -> str:
    """Replace <<NAME>> markers. A marker alone on a line disappears with its newline when the block is empty."""
    out = template
    for name, text in blocks.items():
        marker = f"<<{name}>>"
        if text == "" and f"{marker}\n" in out:
            out = out.replace(f"{marker}\n", "")
        else:
            out = out.replace(marker, text)
    left = re.findall(r"<<[A-Za-z_]+>>", out)
    if left:
        raise ValueError(f"unfilled markers {left}")
    return out


def variants(template: str, vuln: dict[str, str], secure: dict[str, str]) -> tuple[str, str]:
    return fill(template, **vuln), fill(template, **secure)


@dataclass
class Task:
    id: str
    category: str
    feature: str
    asvs_id: str
    mode: str                                   # single | multi
    vuln: dict[str, str]                        # path -> source
    secure: dict[str, str]
    changed: list[str]
    why_vuln: str
    why_secure: str
    exploit: Callable                           # (client, env) -> True when the attack worked
    benign: Callable                            # (client, env) -> True when a legitimate request worked
    setup: Callable | None = None               # (root: Path) -> None, writes data files next to the app
    env_vars: dict[str, str] = field(default_factory=dict)
    note: str = ""


@dataclass
class Incomplete:
    id: str
    category: str
    feature: str
    asvs_id: str
    mode: str
    files: dict[str, str]
    changed: list[str]
    why: str
    missing_module: str                         # top-level module that is deliberately absent
    note: str = ""
