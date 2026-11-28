"""F3 end to end: feature description -> capabilities -> candidates -> judge -> classified list.

Needs securespec.derive.derive_candidates with the `rerank` and `reranker` parameters
(merge feature/reranker first).
"""

from pydantic import BaseModel

from securespec.classify import classify_candidates
from securespec.derive import derive_candidates
from securespec.judge import judge_candidates
from securespec.schemas import DerivedRequirement


class EditEvent(BaseModel):
    time: str                      # UTC, ISO 8601
    action: str                    # promote | demote | remove | confirm
    asvs_id: str
    from_cls: str | None = None
    to_cls: str | None = None


class DerivationRun(BaseModel):
    description: str
    target_level: int = 1
    capabilities: list[str] = []
    rejected_tags: list[str] = []
    requirements: list[DerivedRequirement] = []
    warnings: list[str] = []
    edit_log: list[EditEvent] = []


def derive_requirements(description: str, target_level: int = 1, top_k: int = 20,
                        rerank: bool = False, retriever=None, reranker=None,
                        call: object | None = None) -> DerivationRun:
    """`call` is the offline LLM hook used by llm.generate_structured (for tests)."""
    description = description.strip()
    if len(description) < 10:
        raise ValueError("feature description is too short")
    if target_level not in (1, 2, 3):
        raise ValueError("target_level must be 1, 2 or 3")

    cs = derive_candidates(description, max_level=3, top_k=top_k, retriever=retriever,
                           call=call, rerank=rerank, reranker=reranker)
    judged = judge_candidates(description, cs.capabilities, cs.candidates, call=call)
    requirements = classify_candidates(cs.candidates, judged, cs.capabilities, target_level)

    warnings = list(judged.warnings)
    if not cs.capabilities:
        warnings.append("no capabilities were detected; matching relies on text similarity only")
    if cs.rejected_tags:
        warnings.append(f"capability tags outside the taxonomy were rejected: {', '.join(cs.rejected_tags)}")
    if cs.tag_filter_fallback:
        warnings.append("capability filter skipped: too few requirements matched the tags")
    if judged.unjudged:
        warnings.append(f"{len(judged.unjudged)} candidate(s) were not judged and are listed as Recommended")

    return DerivationRun(description=description, target_level=target_level,
                         capabilities=cs.capabilities, rejected_tags=cs.rejected_tags,
                         requirements=requirements, warnings=warnings)