"""Search over the repository's code for the agent's search_repo tool.

Reuses the tokenizer and rank fusion from securespec.retrieval (the ASVS retriever) rather than
re-implementing them. Chunks are functions and classes. Dense embeddings are optional: without an
embedder the search is BM25 only, which keeps tests and CI offline. Embeddings can be cached per commit.
"""
import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from rank_bm25 import BM25Okapi

from securespec.retrieval import rrf_fuse, tokenize

MAX_CHUNK_CHARS = 3000
CLASS_HEADER_LINES = 30
DENSE_POOL = 50
_CAMEL = re.compile(r"([a-z0-9])([A-Z])")


def code_tokens(text: str) -> List[str]:
    """tokenize() splits on underscores; this also splits camelCase (getCurrentUser)."""
    return tokenize(_CAMEL.sub(r"\1 \2", text))


@dataclass
class Chunk:
    file: str
    symbol: str
    start: int
    end: int
    text: str


def build_chunks(index) -> List[Chunk]:
    chunks: List[Chunk] = []
    for path in sorted(index.modules):
        lines = index.texts[path].splitlines()
        for qual, d in index.modules[path].defs.items():
            if d.kind == "variable":
                continue
            end = d.end if d.kind == "function" else min(d.end, d.start + CLASS_HEADER_LINES)
            chunks.append(Chunk(path, qual, d.start, end, "\n".join(lines[d.start - 1:end])[:MAX_CHUNK_CHARS]))
    return chunks


class CodeIndex:
    def __init__(self, index, embedder=None, cache_dir: Optional[Path] = None, commit: Optional[str] = None):
        self.chunks = build_chunks(index)
        self._embedder = embedder
        self._cache_dir = Path(cache_dir) if cache_dir else None
        self._commit = re.sub(r"[^A-Za-z0-9_.-]", "", commit or "")[:64] or None
        docs = [code_tokens(f"{c.file} {c.symbol} {c.text}") for c in self.chunks]
        self._doc_sets = [set(d) for d in docs]
        self._bm25 = BM25Okapi(docs) if any(docs) else None
        self._matrix: Optional[np.ndarray] = None

    def _fingerprint(self) -> str:
        h = hashlib.sha256()
        for c in self.chunks:
            h.update(f"{c.file}\0{c.symbol}\0{c.text}\0".encode())
        return h.hexdigest()

    def _dense_matrix(self) -> np.ndarray:
        if self._matrix is not None:
            return self._matrix
        fp = self._fingerprint()
        cache = self._cache_dir / f"code_{self._commit}.npz" if (self._cache_dir and self._commit) else None
        if cache and cache.exists():
            with np.load(cache, allow_pickle=False) as z:
                if str(z["fingerprint"]) == fp:
                    self._matrix = z["matrix"]
                    return self._matrix
        self._matrix = self._embedder.encode([f"{c.symbol}\n{c.text}" for c in self.chunks], is_query=False)
        if cache:
            cache.parent.mkdir(parents=True, exist_ok=True)
            np.savez(cache, fingerprint=np.array(fp), matrix=self._matrix)
        return self._matrix

    def search(self, query: str, k: int = 5) -> List[Tuple[Chunk, float]]:
        q_tokens = code_tokens(query)
        if not self.chunks or not q_tokens:
            return []
        rankings = []
        if self._bm25 is not None:
            scores = self._bm25.get_scores(q_tokens)
            q_set = set(q_tokens)
            # BM25 idf is 0 for a term found in half the documents (tiny repos), so filter on real
            # token overlap and use the score only for ordering.
            overlap = [len(q_set & ds) for ds in self._doc_sets]
            rankings.append([i for i in sorted(range(len(self.chunks)), key=lambda i: (-float(scores[i]), -overlap[i], i))
                             if overlap[i] > 0])
        if self._embedder is not None:
            sims = self._dense_matrix() @ self._embedder.encode([query], is_query=True)[0]
            rankings.append(sorted(range(len(self.chunks)), key=lambda i: (-float(sims[i]), i))[:DENSE_POOL])
        fused = rrf_fuse([r for r in rankings if r])[:max(1, k)]
        return [(self.chunks[i], float(s)) for i, s in fused]
