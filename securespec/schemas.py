"""Interfaces agreed in week 1: verdict schema + requirement schema. Change only by team agreement."""
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator

class Verdict(str, Enum):
    SATISFIED = "Satisfied"
    VIOLATED = "Violated"
    INSUFFICIENT = "Insufficient Evidence"

class ReqClass(str, Enum):
    MANDATORY = "Mandatory"
    RECOMMENDED = "Recommended"
    NOT_APPLICABLE = "Not applicable"

class Source(str, Enum):
    STATIC_CONFIRMED = "static-confirmed"
    STATIC_ONLY = "static-only"
    SEMANTIC_ONLY = "semantic-only"
    NONE = "none"

class AsvsRequirement(BaseModel):
    asvs_id: str                      # e.g. v5.0.0-6.2.1
    chapter: str
    section: str
    text: str
    level: int = Field(ge=1, le=3)
    capability_tags: List[str] = []
    verifiability: str = "code"       # code | configuration | process

class DerivedRequirement(BaseModel):
    requirement: AsvsRequirement
    cls: ReqClass
    reason: str
    trigger_phrase: str               # quoted phrase from the feature description
    confirmed: bool = False

class EvidenceSpan(BaseModel):
    file: str
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)
    quoted_code: str

class VerificationResult(BaseModel):
    asvs_id: str
    verdict: Verdict
    source: Source = Source.NONE
    severity: Optional[str] = None    # Critical/High/Medium/Low for Violated
    cwe: Optional[str] = None
    evidence: List[EvidenceSpan] = []
    missing_context: List[str] = []
    explanation: str = ""
    suggested_fix: Optional[str] = None
    flags: List[str] = []

    @field_validator("severity")
    @classmethod
    def _sev(cls, v):
        if v is not None and v not in {"Critical", "High", "Medium", "Low"}:
            raise ValueError("bad severity")
        return v

    def downgraded_if_unsupported(self) -> "VerificationResult":
        """Core product rule: never silently invent certainty."""
        if self.verdict in (Verdict.SATISFIED, Verdict.VIOLATED) and not self.evidence:
            r = self.model_copy(deep=True)
            r.verdict = Verdict.INSUFFICIENT
            r.flags.append("downgraded:no_validated_evidence")
            return r
        return self

class RunInput(BaseModel):
    feature_description: str = Field(min_length=10)
    code: Optional[str] = None
    pr_url: Optional[str] = None
    target_level: int = 1
    assumptions: List[str] = []       # shown in report, never turned into Satisfied
