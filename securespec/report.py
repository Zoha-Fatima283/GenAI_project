"""F5 - the report: one Pydantic model built from a finished run, plus Markdown rendering.

Everything the model wrote (explanations, suggested fixes, missing-context lines) is UNTRUSTED text: it was
produced by a model that read hostile code. This module never renders it as Markdown/HTML that could load a
remote image or hide a link; it is shown as plain text. The report contains evidence snippets and locations,
never whole source files (privacy rule, proposal section 7).
"""
import re
from collections.abc import Mapping, Sequence
from typing import Any

from pydantic import BaseModel

from securespec.schemas import Verdict

DISCLAIMERS = [
    "Ship It? is a review aid, not a penetration test. It reads the code it was given and nothing else.",
    "Satisfied means positive evidence of a control was found in the analysed code and nothing contradicted it. "
    "It does not mean the application is secure.",
    "Insufficient Evidence means the deciding logic could not be located or validated: a person must check it.",
    "Suggested fixes are unverified suggestions. The tool never changes code.",
]
_VERDICT_ORDER = {Verdict.VIOLATED.value: 0, Verdict.INSUFFICIENT.value: 1, Verdict.SATISFIED.value: 2}
_SEVERITY_ORDER = {"Critical": 0, "High": 1, "Medium": 2, "Low": 3, None: 4}
MAX_TEXT = 4000

_PAREN = r"\((?:[^()]|\([^()]*\))*\)"                       # one level of nested parentheses
_IMAGE = re.compile(r"!\[[^\]]*\]" + _PAREN)
_REF_IMAGE = re.compile(r"!\[[^\]]*\]\[[^\]]*\]")        # ![alt][ref] / ![ref][]: renders an image from a link definition
_REF_DEF = re.compile(r"(?m)^[ ]{0,3}\[[^\]\n]+\]:[ \t]*\S.*$")      # [ref]: https://...  (the definition behind such an image)
_LINK = re.compile(r"\[([^\]]*)\]\(((?:[^()]|\([^()]*\))*)\)")
_HTML = re.compile(r"[<>]")
_CONTROL = re.compile("[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069\U000e0000-\U000e007f]")   # incl. bidi overrides and Unicode tag characters
_MENTION = re.compile(r"@(?=[A-Za-z0-9_])")


def safe_text(text: str | None, limit: int = MAX_TEXT) -> str:
    """Make untrusted text harmless in Markdown and in a browser: no images, no clickable links, no HTML,
    no control or bidirectional-override characters, no @mentions, bounded length."""
    t = _CONTROL.sub("", str(text or ""))
    t = _IMAGE.sub("[image removed]", t)
    t = _REF_IMAGE.sub("[image removed]", t)
    t = _REF_DEF.sub("[link reference removed]", t)
    t = _LINK.sub(lambda m: f"{m.group(1)} ({m.group(2).replace('://', ':/ /')})", t)
    t = _HTML.sub(lambda m: "&lt;" if m.group(0) == "<" else "&gt;", t)
    t = _MENTION.sub("@​", t)
    return t if len(t) <= limit else t[:limit - 20].rstrip() + " [truncated]"


def fence_for(code: str) -> str:
    """A backtick fence longer than any run of backticks inside `code`, so evidence cannot close its own fence."""
    longest = max((len(m) for m in re.findall(r"`+", code)), default=0)
    return "`" * max(3, longest + 1)


class ReportEvidence(BaseModel):
    file: str
    start_line: int
    end_line: int
    quoted_code: str


class ReportFinding(BaseModel):
    asvs_id: str
    chapter: str = ""
    section: str = ""
    requirement_text: str = ""
    level: int = 1
    requirement_class: str = ""
    why_it_applies: str = ""
    trigger_phrase: str = ""
    verdict: str
    source: str = "none"
    severity: str | None = None
    cwe: str | None = None
    evidence: list[ReportEvidence] = []
    missing_context: list[str] = []
    explanation: str = ""
    suggested_fix: str | None = None
    flags: list[str] = []


class NotVerified(BaseModel):
    asvs_id: str
    requirement_text: str
    requirement_class: str
    reason: str


class ContextSummary(BaseModel):
    commit: str | None = None
    files_analysed: list[str] = []
    files_not_analysed: list[str] = []           # "path: reason"
    files_read: list[str] = []                   # "path (reason)"
    searches: int = 0
    unresolved: list[str] = []
    notes: list[str] = []
    context_truncated: bool = False


class Report(BaseModel):
    run_id: str
    status: str
    mode: str
    pr_url: str | None = None
    head_sha: str | None = None
    description: str
    target_level: int
    assumptions: list[str] = []
    counts: dict = {}
    findings: list[ReportFinding] = []
    not_verified: list[NotVerified] = []
    context: ContextSummary = ContextSummary()
    warnings: list[str] = []
    disclaimers: list[str] = DISCLAIMERS
    error: str | None = None


def _describe_unresolved(u: Mapping[str, Any]) -> str:
    by = f", used by {u['referenced_by']}" if u.get("referenced_by") else ""
    return f"{u.get('name')} (written in {u.get('file')}:{u.get('line')}{by}): {u.get('reason')}"


def build_report(run: Mapping[str, Any]) -> Report:
    """`run` is the API's RunView as a dict (or any mapping with the same keys)."""
    derived = {d["requirement"]["asvs_id"]: d for d in (run.get("derivation") or {}).get("requirements", [])}
    findings: list[ReportFinding] = []
    for r in run.get("results") or []:
        d = derived.get(r["asvs_id"], {})
        req = d.get("requirement", {})
        findings.append(ReportFinding(
            asvs_id=r["asvs_id"], chapter=req.get("chapter", ""), section=req.get("section", ""),
            requirement_text=req.get("text", ""), level=req.get("level", 1), requirement_class=d.get("cls", ""),
            why_it_applies=d.get("reason", ""), trigger_phrase=d.get("trigger_phrase", ""),
            verdict=r["verdict"], source=r.get("source", "none"), severity=r.get("severity"), cwe=r.get("cwe"),
            evidence=[ReportEvidence(**e) for e in r.get("evidence", [])],
            missing_context=list(r.get("missing_context", [])), explanation=r.get("explanation", ""),
            suggested_fix=r.get("suggested_fix"), flags=list(r.get("flags", []))))
    findings.sort(key=lambda f: (_VERDICT_ORDER.get(f.verdict, 9), _SEVERITY_ORDER.get(f.severity, 9), f.asvs_id))
    verified_ids = {f.asvs_id for f in findings}
    not_verified = [NotVerified(asvs_id=i, requirement_text=d["requirement"]["text"], requirement_class=d["cls"],
                                reason=("Not applicable or process-only: not verified. " if d["cls"] == "Not applicable"
                                        else "Not confirmed by the developer: not verified. ") + (d.get("reason") or ""))
                    for i, d in derived.items() if i not in verified_ids]
    ctx = run.get("context") or {}
    context = ContextSummary(
        commit=ctx.get("commit"), files_analysed=list(ctx.get("analysed", [])),
        files_not_analysed=[f"{n['path']}: {n['reason']}" for n in ctx.get("not_analysed", [])],
        files_read=[f"{f['path']} ({f['reason']})" for f in ctx.get("files_read", [])],
        searches=len(ctx.get("searched", [])), unresolved=[_describe_unresolved(u) for u in ctx.get("unresolved", [])],
        notes=list(ctx.get("notes", [])), context_truncated=bool(ctx.get("context_truncated")))
    counts = {v.value: sum(1 for f in findings if f.verdict == v.value) for v in Verdict}
    counts["verified"] = len(findings)
    counts["not_verified"] = len(not_verified)
    return Report(run_id=run["id"], status=run["status"], mode=run["mode"], pr_url=run.get("pr_url"),
                  head_sha=run.get("head_sha"), description=run["description"], target_level=run["target_level"],
                  assumptions=list(run.get("assumptions", [])), counts=counts, findings=findings,
                  not_verified=not_verified, context=context, warnings=list(run.get("warnings", [])),
                  error=run.get("error"))


def _bullets(items: Sequence[str], limit: int = 30) -> list[str]:
    out = [f"- {safe_text(i, 600)}" for i in items[:limit]]
    if len(items) > limit:
        out.append(f"- ... and {len(items) - limit} more")
    return out


def render_markdown(rep: Report) -> str:
    """Plain, safe Markdown. Used for download and (summary part) for the pull-request review."""
    c = rep.counts
    out = ["# Ship It? security requirement report",
           "",
           f"Feature: {safe_text(rep.description, 600)}",
           f"Target ASVS level: {rep.target_level} (ASVS 5.0.0) | Mode: {rep.mode}"
           + (f" | Commit: {safe_text(rep.head_sha or '', 40)}" if rep.head_sha else ""),
           "",
           f"**Violated: {c.get('Violated', 0)} | Insufficient Evidence: {c.get('Insufficient Evidence', 0)} | "
           f"Satisfied: {c.get('Satisfied', 0)}** (of {c.get('verified', 0)} verified requirements)", ""]
    if rep.error:
        out += [f"**The run failed:** {safe_text(rep.error, 300)}", ""]
    for w in rep.warnings:
        out.append(f"> Warning: {safe_text(w, 400)}")
    if rep.assumptions:
        out += ["", "## Developer assumptions (never treated as evidence)"] + _bullets(rep.assumptions)
    for f in rep.findings:
        sev = f" | Severity: {f.severity}" if f.severity else ""
        cwe = f" | {safe_text(f.cwe, 40)}" if f.cwe else ""
        out += ["", f"## {f.verdict}: {f.asvs_id}{sev}{cwe}", "", safe_text(f.requirement_text, 800), "",
                f"Basis: {f.source}" + (f" | Flags: {', '.join(safe_text(x, 60) for x in f.flags)}" if f.flags else "")]
        if f.explanation:
            out += ["", safe_text(f.explanation)]
        for e in f.evidence:
            fence = fence_for(e.quoted_code)
            out += ["", f"Evidence: {safe_text(e.file, 200)} lines {e.start_line}-{e.end_line}", fence + "python",
                    e.quoted_code.replace("\r", ""), fence]
        if f.missing_context:
            out += ["", "Missing context (a person should check):"] + _bullets(f.missing_context)
        if f.suggested_fix:
            out += ["", "Suggested fix (unverified):", safe_text(f.suggested_fix)]
    if rep.not_verified:
        out += ["", "## Not verified"]
        out += [f"- {n.asvs_id} ({n.requirement_class}): {safe_text(n.reason, 300)}" for n in rep.not_verified[:50]]
    cx = rep.context
    out += ["", "## What was analysed", f"- Files analysed: {', '.join(cx.files_analysed) or 'none'}"]
    if cx.files_not_analysed:
        out += ["- Files NOT analysed (never treated as Satisfied):"] + ["  " + b for b in _bullets(cx.files_not_analysed)]
    if cx.unresolved:
        out += ["- Code the tool could not read (a deciding control could live there):"] + ["  " + b for b in _bullets(cx.unresolved)]
    out += [f"- Context files read: {len(cx.files_read)}; searches: {cx.searches}"]
    if cx.context_truncated:
        out.append("- Context was truncated by the size limit.")
    out += ["", "## Limits of this report"] + [f"- {d}" for d in rep.disclaimers]
    return "\n".join(out) + "\n"


def render_review_body(rep: Report, report_url: str | None = None, limit: int = 20) -> str:
    """The text of the pull-request review. Short, plain, safe. Never contains code beyond file:line locations."""
    c = rep.counts
    out = ["**Ship It? security requirement review**", "",
           f"Violated: {c.get('Violated', 0)} | Insufficient Evidence: {c.get('Insufficient Evidence', 0)} | "
           f"Satisfied: {c.get('Satisfied', 0)}", ""]
    shown = [f for f in rep.findings if f.verdict != Verdict.SATISFIED.value][:limit]
    for f in shown:
        where = f" ({safe_text(f.evidence[0].file, 120)}:{f.evidence[0].start_line})" if f.evidence else ""
        sev = f" [{f.severity}]" if f.severity else ""
        out.append(f"- **{f.verdict}**{sev} {f.asvs_id}{where}: {safe_text(f.explanation or f.requirement_text, 280)}")
    rest = len([f for f in rep.findings if f.verdict != Verdict.SATISFIED.value]) - len(shown)
    if rest > 0:
        out.append(f"- ... and {rest} more")
    if not shown:
        out.append("No violations and no open questions among the verified requirements.")
    if report_url:
        out += ["", f"Full report: {safe_text(report_url, 200)}"]
    out += ["", "_Automated review aid, not a penetration test. Posted as a comment only: it cannot approve or block a merge, "
            "and it never changes code. Insufficient Evidence means a person must check._"]
    return "\n".join(out)
