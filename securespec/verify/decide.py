"""The deterministic verdict (proposal Table 8). decide() is a pure function: same inputs, same verdict. The model
cannot talk its way past it because every claim is re-checked here against the real code.

Safety rules beyond Table 8 (all fail towards Insufficient Evidence, never towards Satisfied):
  S1 Satisfied needs: valid executable positive evidence, verifier agreement, NO blocker for the route, and a Semgrep
     run that covered every analysed file (a tool that did not run is 'unknown', not 'clean').
  S2 A Violated claim of kind 'absence' (a control is missing) needs no blocker either: the control may be unread.
  S3 A Violated claim needs 2 agreeing samples and verifier agreement unless Semgrep confirms it.
"""
from securespec.context.tools import RepoContext
from securespec.schemas import DerivedRequirement, EvidenceSpan, Source, Verdict, VerificationResult
from securespec.verify.evidence import blockers, inert_evidence, validate_spans
from securespec.verify.invariants import decided_flag
from securespec.verify.types import AgentClaim, StaticFinding, StaticResult

SEVERITIES = {"Critical", "High", "Medium", "Low"}


def _sev(x: str | None) -> str | None:
    return x if x in SEVERITIES else None


def _result(req: DerivedRequirement, verdict: Verdict, source: Source, *, claim: AgentClaim | None = None,
            evidence: list[EvidenceSpan] | None = None, explanation: str = "", flags: list[str] | None = None,
            missing: list[str] | None = None, finding: StaticFinding | None = None) -> VerificationResult:
    violated = verdict == Verdict.VIOLATED
    return VerificationResult(
        asvs_id=req.requirement.asvs_id, verdict=verdict, source=source,
        severity=(_sev(claim.severity if claim else None) or _sev(finding.severity if finding else None) or "Medium") if violated else None,
        cwe=(claim.cwe if claim and claim.cwe else (finding.cwe if finding else None)) if violated else None,
        evidence=evidence or [], missing_context=missing or [], explanation=explanation[:2000],
        suggested_fix=(claim.suggested_fix if claim and violated else None), flags=(flags or []) + [decided_flag()])


def _static_evidence(ctx: RepoContext, f: StaticFinding) -> list[EvidenceSpan]:
    """Evidence for a static finding is the real code at its lines, read from the context, never Semgrep's own text."""
    end = min(f.end_line, f.start_line + 9)
    text = ctx.read_lines(f.file, f.start_line, end)
    if text is None:
        return []
    span = EvidenceSpan(file=f.file, start_line=f.start_line, end_line=end, quoted_code=text)
    spans, why = validate_spans(ctx, [span])
    return spans if not why else []


def _places_searched(ctx: RepoContext) -> list[str]:
    s = ctx.bundle.searched
    return [f"{x.action}({x.target}): {x.outcome}" for x in s[-8:]]


def decide(req: DerivedRequirement, claim: AgentClaim | None, static: StaticResult, ctx: RepoContext) -> VerificationResult:
    route = claim.route if claim else None
    block = blockers(ctx, route)
    mapped = static.findings if static.ran else []
    covers_all = static.ran and all(p in static.covered_files for p in ctx.bundle.analysed)
    flags: list[str] = []
    if not static.ran:
        flags.append("static_not_run")
    elif not covers_all:
        flags.append("static_partial_coverage")

    claim_spans: list[EvidenceSpan] = []
    claim_why: str | None = "no_claim"
    if claim is not None and claim.verdict != Verdict.INSUFFICIENT:
        claim_spans, claim_why = validate_spans(ctx, claim.evidence)
        if claim_why is None and claim.verdict == Verdict.SATISFIED:                  # decision v2: dead/unreachable code proves nothing
            inert = inert_evidence(ctx, claim_spans)
            if inert:
                claim_spans, claim_why = [], f"inert_evidence:{inert}"

    llm_violation = (claim is not None and claim.verdict == Verdict.VIOLATED and claim_why is None
                     and claim.verifier_agrees)
    llm_satisfied = (claim is not None and claim.verdict == Verdict.SATISFIED and claim_why is None
                     and claim.verifier_agrees and not block)

    # ------------------------------------------------------------------ Semgrep found something (rules 1-3)
    if mapped:
        finding = mapped[0]
        static_ev = _static_evidence(ctx, finding)
        if llm_satisfied:                                                         # rule 2: a conflict is never overruled
            return _result(req, Verdict.INSUFFICIENT, Source.NONE, claim=claim, evidence=claim_spans, finding=finding,
                           flags=flags + ["conflict:static_vs_llm"],
                           explanation=(f"CONFLICT. Static analysis (rule {finding.rule_id}, {finding.file}:{finding.start_line}) "
                                        "reports a problem; the model found a control with valid evidence. Both views are "
                                        f"shown; a person must decide. Static: {finding.message[:300]} | "
                                        f"Model: {(claim.explanation if claim else '')[:600]}"),
                           missing=["resolve the conflict between the static finding and the model's evidence"])
        if not static_ev:
            return _result(req, Verdict.INSUFFICIENT, Source.NONE, claim=claim, finding=finding, flags=flags + ["static_evidence_invalid"],
                           explanation="Static analysis reported a finding but its location is not valid evidence in the analysed code.",
                           missing=["static finding could not be validated"])
        if llm_violation:                                                         # rule 1
            return _result(req, Verdict.VIOLATED, Source.STATIC_CONFIRMED, claim=claim, evidence=claim_spans or static_ev,
                           finding=finding, flags=flags, explanation=claim.explanation if claim else "")
        return _result(req, Verdict.VIOLATED, Source.STATIC_ONLY, claim=claim, evidence=static_ev, finding=finding,   # rule 3
                       flags=flags + ["unconfirmed"],
                       explanation=f"Static rule {finding.rule_id} reports: {finding.message[:400]} (not confirmed by the model).")

    # ------------------------------------------------------------------ no Semgrep finding (rules 4-7)
    if claim is not None and claim.verdict == Verdict.VIOLATED:
        absence = claim.kind == "absence"
        if llm_violation and claim.agreeing_samples >= 2 and not (absence and block):
            if absence:
                flags.append("claim:absence")
            return _result(req, Verdict.VIOLATED, Source.SEMANTIC_ONLY, claim=claim, evidence=claim_spans, flags=flags,
                           explanation=claim.explanation)                          # rule 4 (+S2, S3)
        why = (claim_why or ("verifier_disagrees" if not claim.verifier_agrees else
                             "needs_two_samples" if claim.agreeing_samples < 2 else "absence_with_unread_code"))
        return _result(req, Verdict.INSUFFICIENT, Source.NONE, claim=claim,                                         # rule 5
                       flags=flags + [f"logged:violated_claim_rejected:{why}"],
                       explanation=f"A violation was suggested but could not be validated ({why}); a person should check.",
                       missing=(claim.missing_context + block)[:20])

    if llm_satisfied and static.ran and covers_all:                                                                 # rule 6 (+S1)
        return _result(req, Verdict.SATISFIED, Source.SEMANTIC_ONLY, claim=claim, evidence=claim_spans, flags=flags,
                       explanation=claim.explanation)

    # rule 7 and every safety downgrade
    missing = list(claim.missing_context) if claim else []
    if claim is not None and claim.verdict == Verdict.SATISFIED:
        if block:
            flags.append("satisfied_blocked_by_unread_code")
        elif claim_why:
            flags.append(f"logged:satisfied_claim_rejected:{claim_why}")
        elif not claim.verifier_agrees:
            flags.append("logged:satisfied_claim_rejected:verifier_disagrees")
    missing += block + ctx.missing_context()
    missing += _places_searched(ctx)
    seen: set[str] = set()
    missing = [m for m in missing if not (m in seen or seen.add(m))][:25]
    why = ("The deciding control could be in code that was not read." if block else
           "No validated positive evidence was found in the analysed code.")
    return _result(req, Verdict.INSUFFICIENT, Source.NONE, claim=claim, flags=flags, missing=missing,
                   explanation=why + (" Static analysis did not run for this check." if not static.ran else ""))
