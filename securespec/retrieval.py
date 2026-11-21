"""Hybrid retrieval over ASVS: BM25 + dense embeddings + reciprocal rank fusion."""
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Hashable, List, Optional, Sequence, Tuple

import numpy as np
from rank_bm25 import BM25Okapi

from securespec.schemas import AsvsRequirement

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
RRF_K = 60
MODES = ("bm25", "dense", "hybrid")

_TOKEN = re.compile(r"[a-z0-9]+")
_STOP = frozenset("a an and are as at be by for from in is it of on or that the to with".split())


def tokenize(text: str) -> List[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in _STOP]


def rrf_fuse(rankings: Sequence[Sequence[Hashable]], k: int = RRF_K) -> List[Tuple[Hashable, float]]:
    """Reciprocal rank fusion: score = sum over rankings of 1 / (k + rank)."""
    scores: Dict[Hashable, float] = {}
    for ranking in rankings:
        for rank, key in enumerate(ranking, start=1):
            scores[key] = scores.get(key, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda kv: (-kv[1], str(kv[0])))


class BgeEmbedder:
    """Lazy wrapper so importing this module never downloads a model."""
    def __init__(self, model_name: str = EMBED_MODEL):
        self.model_name = model_name
        self._model = None

    def encode(self, texts: Sequence[str], is_query: bool = False) -> np.ndarray:
        if self._model is None:
            from sentence_transformers import SentenceTransformer
            self._model = SentenceTransformer(self.model_name)
        texts = [QUERY_PREFIX + t for t in texts] if is_query else list(texts)
        vecs = self._model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return np.asarray(vecs, dtype=np.float32)


@dataclass
class Hit:
    req: AsvsRequirement
    score: float
    bm25_rank: Optional[int] = None
    dense_rank: Optional[int] = None
    rerank_score: Optional[float] = None

@dataclass
class SearchResult:
    hits: List[Hit]
    tag_filter_applied: bool
    tag_filter_fallback: bool   # tags were given but too few requirements matched
    pool_size: int


def doc_text(r: AsvsRequirement) -> str:
    return f"{r.chapter}. {r.section}. {r.text}"


class HybridRetriever:
    def __init__(self, reqs: Sequence[AsvsRequirement], embedder=None,
                 cache_path: Optional[Path] = Path("data/asvs_embeddings.npz")):
        self.reqs = list(reqs)
        self._embedder = embedder or BgeEmbedder()
        self._cache_path = Path(cache_path) if cache_path else None
        self._bm25 = BM25Okapi([tokenize(doc_text(r)) for r in self.reqs])
        self._matrix: Optional[np.ndarray] = None

    def _fingerprint(self) -> str:
        h = hashlib.sha256(EMBED_MODEL.encode())
        for r in self.reqs:
            h.update(r.asvs_id.encode())
            h.update(doc_text(r).encode())
        return h.hexdigest()

    def _doc_matrix(self) -> np.ndarray:
        if self._matrix is not None:
            return self._matrix
        fp = self._fingerprint()
        if self._cache_path and self._cache_path.exists():
            with np.load(self._cache_path, allow_pickle=False) as z:
                if str(z["fingerprint"]) == fp:
                    self._matrix = z["matrix"]
                    return self._matrix
        self._matrix = self._embedder.encode([doc_text(r) for r in self.reqs], is_query=False)
        if self._cache_path:
            self._cache_path.parent.mkdir(parents=True, exist_ok=True)
            np.savez(self._cache_path, fingerprint=np.array(fp), matrix=self._matrix)
        return self._matrix

    def _pool(self, tags, max_level, min_pool) -> Tuple[List[int], bool, bool]:
        allowed = [i for i, r in enumerate(self.reqs) if r.level <= max_level]
        wanted = set(tags or [])
        if not wanted:
            return allowed, False, False
        tagged = [i for i in allowed if wanted & set(self.reqs[i].capability_tags)]
        if len(tagged) >= min_pool:
            return tagged, True, False
        return allowed, True, True      # too few matches: skip the filter, and say so

    def search(self, query: str, tags: Optional[Sequence[str]] = None, max_level: int = 3,
           top_k: int = 20, mode: str = "hybrid",
           min_pool: Optional[int] = None) -> SearchResult:
        if mode not in MODES:
            raise ValueError(f"mode must be one of {MODES}")
        pool, applied, fallback = self._pool(tags, max_level, min_pool if min_pool is not None else top_k)
        if not pool:
            return SearchResult([], applied, fallback, 0)

        rankings, bm_rank, dn_rank = [], {}, {}
        if mode in ("bm25", "hybrid"):
            scores = self._bm25.get_scores(tokenize(query))
            order = sorted(pool, key=lambda i: (-float(scores[i]), i))
            bm_rank = {i: r for r, i in enumerate(order, start=1)}
            rankings.append(order)
        if mode in ("dense", "hybrid"):
            q = self._embedder.encode([query], is_query=True)[0]
            sims = self._doc_matrix() @ q
            order = sorted(pool, key=lambda i: (-float(sims[i]), i))
            dn_rank = {i: r for r, i in enumerate(order, start=1)}
            rankings.append(order)

        fused = rrf_fuse(rankings)[:top_k]
        hits = [Hit(self.reqs[i], score, bm_rank.get(i), dn_rank.get(i)) for i, score in fused]
        return SearchResult(hits, applied, fallback, len(pool))