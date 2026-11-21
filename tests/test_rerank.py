import pytest

from securespec.rerank import rerank_hits
from securespec.retrieval import HybridRetriever, Hit
from securespec.schemas import AsvsRequirement


def req(i, tags=(), text="some requirement text"):
    return AsvsRequirement(asvs_id=f"v5.0.0-{i}", chapter="Ch", section="Sec", text=text,
                           level=1, capability_tags=list(tags))


class FakeScorer:
    """Scores by a fixed lookup on the requirement id found in the doc text."""
    def __init__(self, by_id):
        self.by_id = by_id

    def score(self, query, docs):
        return [next(v for k, v in self.by_id.items() if k in d) for d in docs]


def hits(ids):
    return [Hit(req(i, text=f"req {i}"), score=1.0 / (n + 1), bm25_rank=n + 1, dense_rank=n + 1)
            for n, i in enumerate(ids)]


def test_rerank_reorders_and_keeps_fused_fields():
    hs = hits(["a", "b", "c"])
    out = rerank_hits("q", hs, FakeScorer({"a": 0.1, "b": 0.9, "c": 0.5}))
    assert [h.req.asvs_id for h in out] == ["v5.0.0-b", "v5.0.0-c", "v5.0.0-a"]
    assert out[0].rerank_score == 0.9
    assert out[0].bm25_rank == 2 and out[0].score == hs[1].score


def test_rerank_top_k_and_empty():
    out = rerank_hits("q", hits(["a", "b", "c"]), FakeScorer({"a": 3, "b": 2, "c": 1}), top_k=2)
    assert len(out) == 2
    assert rerank_hits("q", [], FakeScorer({})) == []


def test_ties_keep_fused_order():
    out = rerank_hits("q", hits(["a", "b", "c"]), FakeScorer({"a": 1, "b": 1, "c": 1}))
    assert [h.req.asvs_id for h in out] == ["v5.0.0-a", "v5.0.0-b", "v5.0.0-c"]


def test_scorer_length_mismatch_raises():
    class Bad:
        def score(self, q, d): return [1.0]
    with pytest.raises(ValueError):
        rerank_hits("q", hits(["a", "b"]), Bad())


def test_min_pool_controls_tag_filter_fallback():
    reqs = [req(1, ["authentication"], "login auth"), req(2, ["authentication"], "token auth"),
            req(3, ["authentication"], "mfa auth"), req(4, [], "other"), req(5, [], "misc")]
    r = HybridRetriever(reqs, embedder=object(), cache_path=None)   # bm25 never touches embedder
    ok = r.search("auth", tags=["authentication"], top_k=2, mode="bm25")
    assert ok.tag_filter_applied and not ok.tag_filter_fallback
    fb = r.search("auth", tags=["authentication"], top_k=2, min_pool=4, mode="bm25")
    assert fb.tag_filter_fallback and fb.pool_size == 5