"""The verification agent: a bounded tool-calling loop that ends in ONE structured claim, plus the independent verifier.

The model can read code and submit a claim. It cannot decide anything: decide() re-checks every claim against the real
code, and the loop gives the model no tool that changes anything, reaches the network or reads outside the repository.
"""
import json
import logging
import secrets
from typing import Any, Literal

from pydantic import BaseModel, Field, ValidationError

from securespec.config import settings
from securespec.context.tools import RepoContext, ToolError
from securespec.schemas import DerivedRequirement, EvidenceSpan, Verdict
from securespec.verify import prompts
from securespec.verify.budget import RunBudget
from securespec.verify.model import AgentModel, ModelError, ToolCall, ToolSpec
from securespec.verify.types import MAX_SPANS, AgentClaim

log = logging.getLogger(__name__)
MAX_TOOL_OUTPUT = 12_000
MAX_TURNS_EXTRA = 3                      # turns beyond the tool-call limit that may be spent on invalid submissions


class EvidenceRef(BaseModel):
    file: str = Field(max_length=300)
    start_line: int = Field(ge=1, le=1_000_000)
    end_line: int = Field(ge=1, le=1_000_000)


class SubmitArgs(BaseModel):
    verdict: Literal["Satisfied", "Violated", "Insufficient Evidence"]
    kind: Literal["presence", "defect", "absence"] = "presence"
    route: str | None = Field(default=None, max_length=300)
    evidence: list[EvidenceRef] = Field(default_factory=list, max_length=MAX_SPANS)
    explanation: str = Field(default="", max_length=2000)
    severity: str | None = Field(default=None, max_length=20)
    cwe: str | None = Field(default=None, max_length=20)
    suggested_fix: str | None = Field(default=None, max_length=2000)
    missing_context: list[str] = Field(default_factory=list, max_length=10)


class VerifierAnswer(BaseModel):
    own_verdict: Literal["Satisfied", "Violated", "Insufficient Evidence"]
    cited_lines_support_claim: bool
    reason: str = Field(default="", max_length=800)


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


_S, _I = {"type": "string"}, {"type": "integer"}
TOOLS: list[ToolSpec] = [
    ToolSpec("get_file", "Read a whole (small) file with line numbers.", _obj({"path": _S}, ["path"])),
    ToolSpec("get_slice", "Read lines start_line..end_line (at most 120) of a file.",
             _obj({"path": _S, "start_line": _I, "end_line": _I}, ["path", "start_line", "end_line"])),
    ToolSpec("list_routes", "Parser facts about FastAPI routes: parameters, Depends, inherited router/app dependencies.",
             _obj({"file": _S})),
    ToolSpec("resolve_dependency", "Find where a Depends() callable or any name is defined and read its source.",
             _obj({"name": _S, "from_file": _S}, ["name"])),
    ToolSpec("find_definition", "Where is this symbol defined in the repository?", _obj({"symbol": _S}, ["symbol"])),
    ToolSpec("find_callers", "Who calls this symbol?", _obj({"symbol": _S}, ["symbol"])),
    ToolSpec("search_repo", "Semantic and keyword search over the repository code.", _obj({"query": _S}, ["query"])),
    ToolSpec("get_semgrep_findings", "Static-analysis findings mapped to the requirement under review (may be 'not run').", _obj({})),
    ToolSpec("submit_finding", "Submit your final finding. Call exactly once, last.", _obj({
        "verdict": {"type": "string", "enum": ["Satisfied", "Violated", "Insufficient Evidence"]},
        "kind": {"type": "string", "enum": ["presence", "defect", "absence"]},
        "route": {"type": "string", "description": "file::function of the route this is about"},
        "evidence": {"type": "array", "maxItems": MAX_SPANS, "items": _obj({"file": _S, "start_line": _I, "end_line": _I},
                                                                          ["file", "start_line", "end_line"])},
        "explanation": _S, "severity": {"type": "string", "enum": ["Critical", "High", "Medium", "Low"]}, "cwe": _S,
        "suggested_fix": _S, "missing_context": {"type": "array", "items": _S}}, ["verdict", "kind", "explanation"])),
]
TOOL_NAMES = [t.name for t in TOOLS]
READ_TOOLS = [n for n in TOOL_NAMES if n != "submit_finding"]


def wrap(nonce: str, label: str, body: str) -> str:
    return f"<<<DATA {nonce} {label}>>>\n{body}\n<<<END {nonce}>>>"


def run_tool(ctx: RepoContext, req: DerivedRequirement, call: ToolCall) -> Any:
    a = call.args if isinstance(call.args, dict) else {}
    try:
        if call.name == "get_file":
            return ctx.get_file(str(a.get("path", "")))
        if call.name == "get_slice":
            return ctx.get_slice(str(a.get("path", "")), int(a.get("start_line", 0)), int(a.get("end_line", 0)))
        if call.name == "list_routes":
            return ctx.list_routes(a.get("file") if isinstance(a.get("file"), str) else None)
        if call.name == "resolve_dependency":
            return ctx.resolve_dependency(str(a.get("name", "")), a.get("from_file") if isinstance(a.get("from_file"), str) else None)
        if call.name == "find_definition":
            return ctx.find_definition(str(a.get("symbol", "")))
        if call.name == "find_callers":
            return ctx.find_callers(str(a.get("symbol", "")))
        if call.name == "search_repo":
            return ctx.search_repo(str(a.get("query", "")))
        if call.name == "get_semgrep_findings":
            st = getattr(ctx, "static", None)
            if st is None or not st.ran:
                return {"static_analysis": "did not run: this is NOT the same as 'no findings'"}
            return {"static_analysis": "ran", "findings": [f.model_dump() for f in st.for_requirement(req.requirement.asvs_id).findings]}
    except ToolError as e:
        return {"error": str(e)[:300]}
    except (TypeError, ValueError):
        return {"error": "invalid arguments"}
    return {"error": f"unknown tool '{call.name}'"}


def _render(out: Any) -> str:
    text = out if isinstance(out, str) else json.dumps(out, ensure_ascii=False, default=str)
    return text if len(text) <= MAX_TOOL_OUTPUT else text[:MAX_TOOL_OUTPUT] + "\n[output truncated]"


def _claim_from(args: SubmitArgs, ctx: RepoContext) -> AgentClaim:
    spans = [EvidenceSpan(file=e.file, start_line=e.start_line, end_line=max(e.end_line, 1),
                          quoted_code=ctx.read_lines(e.file, e.start_line, e.end_line) or "") for e in args.evidence]
    return AgentClaim(verdict=Verdict(args.verdict), kind=args.kind, route=args.route, evidence=spans,
                      explanation=args.explanation, severity=args.severity, cwe=args.cwe, suggested_fix=args.suggested_fix,
                      missing_context=args.missing_context)


def user_prompt(req: DerivedRequirement, ctx: RepoContext, nonce: str) -> str:
    r = req.requirement
    routes = json.dumps([{"route": f"{x.file}::{x.function}", "methods": x.methods, "path": x.path,
                          "params": [p.model_dump() for p in x.params],
                          "dependencies": [d.model_dump() for d in x.dependencies],
                          "inherited_dependencies": [d.model_dump() for d in x.inherited_dependencies]}
                         for x in ctx.bundle.routes], default=str)[:6000]
    return prompts.AGENT_USER.format(
        nonce=nonce, code=ctx.render_code(), routes=routes, asvs_id=r.asvs_id, text=r.text, reason=req.reason[:300],
        unresolved="\n".join(ctx.missing_context() + [f"not analysed: {n.path}: {n.reason}" for n in ctx.bundle.not_analysed]) or "none",
        assumptions="\n".join(ctx.bundle.assumptions) or "none")


def run_agent(model: AgentModel, req: DerivedRequirement, ctx: RepoContext, budget: RunBudget) -> tuple[AgentClaim | None, str | None]:
    """One sample. Returns (claim, problem). problem is a short machine-readable flag when no claim could be produced."""
    nonce = secrets.token_hex(8)
    system = prompts.AGENT_SYSTEM.format(max_calls=settings.max_tool_calls)
    history: list[dict] = [{"role": "user", "text": user_prompt(req, ctx, nonce)}]
    tool_calls = 0
    for _ in range(settings.max_tool_calls + 1 + MAX_TURNS_EXTRA):
        stop = budget.stop_reason()
        if stop:
            return None, stop
        allowed = TOOL_NAMES if tool_calls < settings.max_tool_calls else ["submit_finding"]
        try:
            reply = model.step(system, history, TOOLS, allowed, min(float(settings.llm_timeout_s), budget.remaining_s()))
        except ModelError:
            return None, "model_error"
        budget.charge(reply.usage)
        history.append({"role": "model", "reply": reply})
        if not reply.calls:
            return None, "no_tool_call"
        results: list[tuple[ToolCall, str]] = []
        for call in reply.calls:
            if call.name == "submit_finding":
                try:
                    return _claim_from(SubmitArgs.model_validate(call.args), ctx), None
                except (ValidationError, TypeError, ValueError):
                    results.append((call, wrap(nonce, "result", json.dumps({"error": "invalid submit_finding arguments; fix and call it again"}))))
                    continue
            if call.name not in READ_TOOLS or call.name not in allowed or tool_calls >= settings.max_tool_calls:
                results.append((call, wrap(nonce, "result", json.dumps({"error": "this tool is not available now; call submit_finding"}))))
                continue
            tool_calls += 1
            results.append((call, wrap(nonce, "result", _render(run_tool(ctx, req, call)))))
        history.append({"role": "tool", "results": results})
    return None, "no_submission"


def verify_claim(model: AgentModel, req: DerivedRequirement, claim: AgentClaim, ctx: RepoContext, budget: RunBudget) -> bool:
    """Independent second prompt. True only if it reaches the same verdict AND says the cited real lines support the claim."""
    if claim.verdict == Verdict.INSUFFICIENT or budget.stop_reason():
        return False
    nonce = secrets.token_hex(8)
    cited = "\n\n".join(f"{s.file}:{s.start_line}-{s.end_line}\n" +
                        "\n".join(f"{n:>4}| {line}" for n, line in enumerate(s.quoted_code.split("\n"), s.start_line))
                        for s in claim.evidence) or "(no lines cited)"
    prompt = prompts.VERIFIER_USER.format(
        nonce=nonce, code=ctx.render_code(), asvs_id=req.requirement.asvs_id, text=req.requirement.text, verdict=claim.verdict.value,
        kind=claim.kind, route=claim.route, explanation=claim.explanation[:1500].replace("<<<", "<").replace(">>>", ">"), cited=cited,
        unresolved="\n".join(ctx.missing_context() + [f"not analysed: {n.path}: {n.reason}" for n in ctx.bundle.not_analysed]) or "none")
    try:
        ans, usage = model.judge(prompts.VERIFIER_SYSTEM, prompt, VerifierAnswer, min(float(settings.llm_timeout_s), budget.remaining_s()))
    except ModelError:
        return False
    budget.charge(usage)
    return isinstance(ans, VerifierAnswer) and ans.own_verdict == claim.verdict.value and ans.cited_lines_support_claim


def _same_finding(a: AgentClaim, b: AgentClaim) -> bool:
    if b.verdict != a.verdict:
        return False
    if a.route and a.route == b.route:
        return True
    return any(x.file == y.file and x.start_line <= y.end_line and y.start_line <= x.end_line for x in a.evidence for y in b.evidence)
