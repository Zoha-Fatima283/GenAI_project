"""Deterministic classifier (F3): judge result + ASVS metadata -> Mandatory / Recommended / Not applicable.

No LLM here. Rules follow Section 4.3 of the proposal:
  Mandatory      applicable, level <= target level, code-verifiable, strong capability match,
                 and the judge's quoted trigger phrase really appears in the description.
  Recommended    applicable but at a higher level, configuration-verifiable, weaker match,
                 or the quote could not be validated. Also anything the judge did not rule on.
  Not applicable the judge said no, or the requirement is process-only.
Candidate order (retrieval/rerank rank) decides which Mandatory items survive the cap.
"""
from collections.abc import Sequence

from securespec.judge import JudgeResult
from securespec.schemas import DerivedRequirement, ReqClass

MAX_MANDATORY = 12   # Table 14: at most 12 Mandatory requirements verified per run


def _derived(req, cls: ReqClass, reason: str, phrase: str = "") -> DerivedRequirement:
    return DerivedRequirement(requirement=req, cls=cls, reason=reason, trigger_phrase=phrase)


def classify_candidates(candidates: Sequence, judged: JudgeResult, capabilities: Sequence[str],
                        target_level: int = 1,
                        max_mandatory: int = MAX_MANDATORY) -> list[DerivedRequirement]:
    """`candidates` need .requirement (AsvsRequirement). Returns Mandatory, then Recommended,
    then Not applicable, each group in candidate (rank) order. Items demoted by the
    Mandatory cap are appended to the end of the Recommended group."""
    caps = set(capabilities)
    mandatory: list[DerivedRequirement] = []
    recommended: list[DerivedRequirement] = []
    not_applicable: list[DerivedRequirement] = []

    for c in candidates:
        req = c.requirement
        j = judged.judgements.get(req.asvs_id)

        if j is None:
            recommended.append(_derived(req, ReqClass.RECOMMENDED,
                                        "Not ruled on by the applicability judge; kept for review."))
            continue
        if not j.applies:
            not_applicable.append(_derived(req, ReqClass.NOT_APPLICABLE, j.reason or "Judged not applicable."))
            continue
        if req.verifiability == "process":
            not_applicable.append(_derived(req, ReqClass.NOT_APPLICABLE,
                                           "Process-only: cannot be judged from source code."))
            continue

        why_not = []
        if req.level > target_level:
            why_not.append(f"level {req.level} is above the target level {target_level}")
        if req.verifiability != "code":
            why_not.append(f"verifiability is '{req.verifiability}', not code")
        if not (caps & set(req.capability_tags)):
            why_not.append("no capability overlap with the feature")
        if not j.phrase_valid:
            why_not.append("the quoted trigger phrase was not found in the description")

        phrase = j.trigger_phrase if j.phrase_valid else ""
        if why_not:
            recommended.append(_derived(req, ReqClass.RECOMMENDED,
                                        f"{j.reason} (Recommended: {'; '.join(why_not)}.)".strip(), phrase))
        else:
            mandatory.append(_derived(req, ReqClass.MANDATORY, j.reason, phrase))

    if len(mandatory) > max_mandatory:
        for d in mandatory[max_mandatory:]:
            recommended.append(d.model_copy(update={
                "cls": ReqClass.RECOMMENDED,
                "reason": f"{d.reason} (Recommended: over the cap of {max_mandatory} Mandatory per run.)",
            }))
        mandatory = mandatory[:max_mandatory]

    return mandatory + recommended + not_applicable