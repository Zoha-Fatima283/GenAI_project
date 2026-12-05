"""Pure helpers for the interface (no Streamlit import, so they are easy to test)."""
import re
from collections.abc import Mapping
from typing import Any

VERDICT_LABEL = {"Violated": "❌ Violated", "Insufficient Evidence": "⚠️ Insufficient Evidence", "Satisfied": "✅ Satisfied"}
PRIVACY_NOTICE = (
    "Your feature description and code are sent to Google's Gemini API (a hosted model) to be analysed. "
    "Only the changed files and the context files the analysis needs are sent. Pasted code is deleted when the run "
    "ends; the findings, short evidence snippets and a hash of the code are kept until you delete the run. "
    "Do not submit code you are not allowed to share with a third-party model."
)
IN_PROGRESS = {"queued": "Waiting for a worker", "deriving": "Deriving the applicable ASVS requirements",
               "verifying": "Verifying the confirmed requirements"}


_MD_SPECIAL = re.compile(r"([\\`*_{}\[\]()<>#+!|~$&:])")


def plain_md(text: object) -> str:
    """Backslash-escape every Markdown-significant ASCII character, for the places Streamlit always parses as Markdown
    (st.warning, st.error, st.caption). The reader then sees the text exactly as written; no link, image or autolink can form."""
    return _MD_SPECIAL.sub(r"\\\1", str(text))


def numbered(code: str, start_line: int) -> str:
    return "\n".join(f"{n:>4}| {line}" for n, line in enumerate(code.splitlines(), start=start_line))


def verdict_label(verdict: str) -> str:
    return VERDICT_LABEL.get(verdict, verdict)


def split_assumptions(raw: str, max_items: int = 10, max_chars: int = 500) -> list[str]:
    items = [x.strip() for x in raw.splitlines() if x.strip()]
    if len(items) > max_items or any(len(x) > max_chars for x in items):
        raise ValueError(f"at most {max_items} assumptions of {max_chars} characters each")
    return items


def requirement_groups(derivation: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {"Mandatory": [], "Recommended": [], "Not applicable": []}
    for d in derivation.get("requirements", []):
        groups.setdefault(d["cls"], []).append(d)
    return groups


def progress_text(status: str) -> str:
    return IN_PROGRESS.get(status, status)


def runs_per_day(runs: list[Mapping[str, Any]], days: int = 14) -> dict[str, int]:
    """Count runs by UTC date (YYYY-MM-DD) for the activity chart, oldest first, only the last `days` dates that have runs.
    Rows with a missing or unreadable date are skipped, never guessed."""
    counts: dict[str, int] = {}
    for r in runs:
        stamp = str(r.get("created_at") or "")[:10]
        if len(stamp) == 10 and stamp[4] == "-" and stamp[7] == "-" and stamp.replace("-", "").isdigit():
            counts[stamp] = counts.get(stamp, 0) + 1
    return {k: counts[k] for k in sorted(counts)[-days:]}


def share(part: int, whole: int) -> float:
    """part/whole in 0..1 for progress lines; 0 when there is nothing to divide."""
    return 0.0 if whole <= 0 else min(1.0, max(0.0, part / whole))
