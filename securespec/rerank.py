"""Cross-encoder reranking of hybrid retrieval hits (Figure 3 of the proposal).

The hybrid retriever returns a wide pool (RERANK_POOL). The cross-encoder reads
(query, requirement) pairs jointly and reorders them; only the top-K go on to the
applicability judge. Importing this module never downloads a model.
"""
import os
from collections.abc import Sequence
from dataclasses import replace
from functools import lru_cache
from typing import Protocol

from securespec.retrieval import Hit, doc_text

RERANK_MODEL = os.getenv("RERANK_MODEL", "BAAI/bge-reranker-base")
RERANK_POOL = 40   # hits taken from hybrid retrieval before reranking


class Scorer(Protocol):
    def score(self, query: str, docs: Sequence[str]) -> list[float]: ...


class CrossEncoderReranker:
    """Lazy wrapper around sentence-transformers CrossEncoder."""

    def __init__(self, model_name: str = RERANK_MODEL):
        self.model_name = model_name
        self._model = None

    def score(self, query: str, docs: Sequence[str]) -> list[float]:
        if not docs:
            return []
        if self._model is None:
            from sentence_transformers import CrossEncoder
            self._model = CrossEncoder(self.model_name)
        raw = self._model.predict([(query, d) for d in docs], show_progress_bar=False)
        return [float(s) for s in raw]


@lru_cache(maxsize=1)
def get_reranker() -> CrossEncoderReranker:
    """One shared instance so the model is loaded once per process."""
    return CrossEncoderReranker()


def rerank_hits(query: str, hits: Sequence[Hit], scorer: Scorer,
                top_k: int | None = None) -> list[Hit]:
    """Reorder hits by cross-encoder score (descending).

    Each returned Hit keeps its fused score and BM25/dense ranks and gains
    rerank_score. Ties keep the original fused order (stable).
    """
    hits = list(hits)
    if not hits:
        return []
    scores = scorer.score(query, [doc_text(h.req) for h in hits])
    if len(scores) != len(hits):
        raise ValueError(f"scorer returned {len(scores)} scores for {len(hits)} hits")
    order = sorted(range(len(hits)), key=lambda i: (-scores[i], i))
    out = [replace(hits[i], rerank_score=scores[i]) for i in order]
    return out[:top_k] if top_k else out