"""Feature description -> capability tags -> candidate ASVS requirements."""
from pathlib import Path

from pydantic import BaseModel

from securespec.asvs_index import load_asvs
from securespec.capabilities import extract_capabilities
from securespec.rerank import RERANK_POOL, get_reranker, rerank_hits
from securespec.retrieval import HybridRetriever
from securespec.schemas import AsvsRequirement
from securespec.taxonomy import validate_tags

TAGGED_PATH = Path("data/asvs_tagged.jsonl")
BASE_PATH = Path("data/asvs_v5.jsonl")


class Candidate(BaseModel):
    requirement: AsvsRequirement
    score: float
    bm25_rank: int | None = None
    dense_rank: int | None = None
    rerank_score: float | None = None


class CandidateSet(BaseModel):
    capabilities: list[str]
    rejected_tags: list[str]
    tag_filter_applied: bool
    tag_filter_fallback: bool
    candidates: list[Candidate]


def load_knowledge_base() -> list[AsvsRequirement]:
    return load_asvs(TAGGED_PATH if TAGGED_PATH.exists() else BASE_PATH)


def default_retriever() -> HybridRetriever:
    return HybridRetriever(load_knowledge_base())


def build_query(description: str, tags: list[str]) -> str:
    return description + "\n" + " ".join(t.replace("_", " ") for t in tags)


def derive_candidates(description: str, max_level: int = 3, top_k: int = 20,
                      retriever: HybridRetriever | None = None, call=None,
                      rerank: bool = False, reranker=None,
                      capabilities: list[str] | None = None) -> CandidateSet:
    if capabilities is None:
        tags, rejected = extract_capabilities(description, call=call)
    else:
        tags, rejected = validate_tags(capabilities)
    retriever = retriever or default_retriever()
    query = build_query(description, tags)
    if rerank:
        res = retriever.search(query, tags=tags, max_level=max_level,
                               top_k=RERANK_POOL, min_pool=top_k)
        hits = rerank_hits(description, res.hits, reranker or get_reranker(), top_k=top_k)
    else:
        res = retriever.search(query, tags=tags, max_level=max_level, top_k=top_k)
        hits = res.hits
    return CandidateSet(
        capabilities=tags, rejected_tags=rejected,
        tag_filter_applied=res.tag_filter_applied, tag_filter_fallback=res.tag_filter_fallback,
        candidates=[Candidate(requirement=h.req, score=h.score, bm25_rank=h.bm25_rank,
                              dense_rank=h.dense_rank, rerank_score=h.rerank_score) for h in hits])