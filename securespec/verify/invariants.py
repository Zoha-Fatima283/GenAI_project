"""Backstop applied by the job layer to EVERY verifier's output (ours or anyone's), after the verifier returned.
It does not trust the verifier: evidence is re-validated against the real code and a Satisfied is refused whenever the
deciding control could sit in unread code."""
from securespec.context.tools import RepoContext
from securespec.schemas import Source, Verdict, VerificationResult
from securespec.verify.evidence import blockers, inert_evidence, validate_spans


def decided_flag() -> str:
    """v1 = the logic of the measured S run 1; v2 adds the inert-evidence check for Satisfied claims (config.inert_evidence_check)."""
    from securespec.config import settings
    return "decided:v2" if settings.inert_evidence_check else "decided:v1"


DECIDED_FLAG = "decided:v2"      # kept for importers; decide() and enforce() use decided_flag()


def enforce(res: VerificationResult, ctx: RepoContext) -> VerificationResult:
    if res.verdict == Verdict.INSUFFICIENT:
        return res
    out = res.model_copy(deep=True)
    _, why = validate_spans(ctx, out.evidence)
    reason = f"downgraded:invalid_evidence:{why}" if why else None
    if reason is None and out.verdict == Verdict.SATISFIED:
        inert = inert_evidence(ctx, out.evidence)
        if inert:
            reason = f"downgraded:inert_evidence:{inert}"
    if reason is None and out.verdict == Verdict.SATISFIED and not any(f.startswith("decided:") for f in out.flags):
        b = blockers(ctx, None)
        if b:
            reason = "downgraded:unread_code_could_hold_the_control"
            out.missing_context = list(out.missing_context) + b[:10]
    if reason is None:
        return out
    out.verdict, out.source, out.severity, out.cwe, out.suggested_fix = Verdict.INSUFFICIENT, Source.NONE, None, None, None
    out.flags = list(out.flags) + [reason]
    out.explanation = ("The verifier's claim was rejected by the evidence check and downgraded: " + reason.split(":", 1)[1]
                       + ". A person should check this requirement.")
    return out
