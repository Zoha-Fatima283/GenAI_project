import hashlib

import numpy as np

from securespec.retrieval import HybridRetriever, rrf_fuse, tokenize
from securespec.schemas import AsvsRequirement


class HashEmbedder:
    def __init__(self, dim=128):
        self.dim, self.calls = dim, []

    def encode(self, texts, is_query=False):
        self.calls.append(is_query)
        out = np.zeros((len(texts), self.dim), dtype=np.float32)
        for row, t in enumerate(texts):
            for tok in tokenize(t):
                out[row, int(hashlib.md5(tok.encode()).hexdigest(), 16) % self.dim] += 1.0
        norms = np.linalg.norm(out, axis=1, keepdims=True)
        norms[norms == 0] = 1
        return out / norms


def _req(i, text, level=1, tags=()):
    return AsvsRequirement(asvs_id=i, chapter="C", section="S", text=text, level=level,
                           capability_tags=list(tags), verifiability="code")


def _corpus():
    return [
        _req("v5.0.0-1.1.1", "Verify that uploaded files are checked for type and size before storage", 1, ["file_upload"]),
        _req("v5.0.0-1.1.2", "Verify that uploaded files are stored outside the web root", 2, ["file_upload"]),
        _req("v5.0.0-2.1.1", "Verify that passwords are hashed with a slow salted algorithm", 1, ["password_handling"]),
        _req("v5.0.0-3.1.1", "Verify that session tokens are invalidated at logout", 1, ["session_token_handling"]),
        _req("v5.0.0-4.1.1", "Verify that database queries use parameterised statements", 1, ["database_query_construction"]),
        _req("v5.0.0-5.1.1", "Verify that outbound requests only reach allow-listed hosts", 3, ["outbound_http_requests"]),
    ]


def _retriever(tmp_path, embedder=None):
    return HybridRetriever(_corpus(), embedder=embedder or HashEmbedder(), cache_path=tmp_path / "e.npz")


def test_rrf_prefers_items_in_both_rankings():
    fused = rrf_fuse([["a", "b"], ["a", "c"]])
    assert fused[0][0] == "a"


def test_bm25_finds_keyword_match(tmp_path):
    hits = _retriever(tmp_path).search("uploaded files type size", mode="bm25", top_k=3).hits
    assert hits[0].req.asvs_id == "v5.0.0-1.1.1"


def test_dense_finds_overlap(tmp_path):
    hits = _retriever(tmp_path).search("uploaded files type size", mode="dense", top_k=3).hits
    assert hits[0].req.asvs_id == "v5.0.0-1.1.1"


def test_both_upload_requirements_outrank_unrelated(tmp_path):
    ids = [h.req.asvs_id for h in _retriever(tmp_path).search("uploaded files", mode="hybrid", top_k=2).hits]
    assert set(ids) == {"v5.0.0-1.1.1", "v5.0.0-1.1.2"}

def test_hybrid_has_both_ranks(tmp_path):
    h = _retriever(tmp_path).search("session tokens logout", top_k=3).hits[0]
    assert h.req.asvs_id == "v5.0.0-3.1.1" and h.bm25_rank == 1 and h.dense_rank == 1


def test_level_filter(tmp_path):
    r = _retriever(tmp_path)
    ids1 = {h.req.asvs_id for h in r.search("hosts", max_level=1, top_k=10).hits}
    ids3 = {h.req.asvs_id for h in r.search("hosts", max_level=3, top_k=10).hits}
    assert "v5.0.0-5.1.1" not in ids1 and "v5.0.0-5.1.1" in ids3


def test_tag_filter_restricts_pool(tmp_path):
    res = _retriever(tmp_path).search("files", tags=["file_upload"], top_k=2)
    assert res.tag_filter_applied and not res.tag_filter_fallback
    assert {h.req.asvs_id for h in res.hits} == {"v5.0.0-1.1.1", "v5.0.0-1.1.2"}


def test_tag_filter_falls_back_when_too_few(tmp_path):
    res = _retriever(tmp_path).search("files", tags=["cryptography"], top_k=2)
    assert res.tag_filter_applied and res.tag_filter_fallback and res.hits


def test_embedding_cache_is_reused(tmp_path):
    e1, e2 = HashEmbedder(), HashEmbedder()
    _retriever(tmp_path, e1).search("uploaded files", mode="dense")
    _retriever(tmp_path, e2).search("uploaded files", mode="dense")
    assert False in e1.calls and False not in e2.calls