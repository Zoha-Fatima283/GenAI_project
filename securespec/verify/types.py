"""Typed inputs to the deterministic decision. The model fills AgentClaim; Semgrep fills StaticResult.
Neither is trusted: decide() validates every field before it can influence a verdict."""
from typing import Literal

from pydantic import BaseModel, Field

from securespec.schemas import EvidenceSpan, Verdict

MAX_SPANS = 4
MAX_SPAN_LINES = 40
MAX_TOTAL_LINES = 120


class AgentClaim(BaseModel):
    """What the agent (after the independent verifier pass) asserts for ONE requirement."""
    verdict: Verdict
    # presence = a control exists (Satisfied) ; defect = visible code does the wrong thing (Violated) ;
    # absence = the control is missing from the route (Violated). Absence claims are only believed when the code
    # around the route is complete (no blockers).
    kind: Literal["presence", "defect", "absence"] = "presence"
    route: str | None = None                  # "file::function" the claim is about
    evidence: list[EvidenceSpan] = Field(default_factory=list)
    explanation: str = ""
    severity: str | None = None
    cwe: str | None = None
    suggested_fix: str | None = None
    missing_context: list[str] = Field(default_factory=list)
    verifier_agrees: bool = False             # independent second prompt agrees with the claim
    agreeing_samples: int = 1                 # samples that reached the same verdict (Violated needs 2)


class StaticFinding(BaseModel):
    rule_id: str
    file: str
    start_line: int
    end_line: int
    message: str = ""
    severity: str | None = None
    cwe: str | None = None


class StaticResult(BaseModel):
    """ran=False or covered_files not including a file means 'unknown', never 'clean'."""
    ran: bool = False
    covered_files: list[str] = Field(default_factory=list)
    findings: list[StaticFinding] = Field(default_factory=list)       # already mapped to THIS requirement
    error: str | None = None
