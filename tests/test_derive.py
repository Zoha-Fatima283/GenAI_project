from securespec.derive import derive_candidates
from securespec.retrieval import HybridRetriever
from tests.test_retrieval import HashEmbedder, _corpus


def test_derive_uses_valid_tags_only(tmp_path):
    r = HybridRetriever(_corpus(), embedder=HashEmbedder(), cache_path=tmp_path / "e.npz")
    fake = lambda *a: '{"capabilities": ["file_upload", "make_coffee"], "rationale": ""}'
    out = derive_candidates("Users can upload profile pictures", retriever=r, call=fake, top_k=2)
    assert out.capabilities == ["file_upload"] and out.rejected_tags == ["make_coffee"]
    assert out.tag_filter_applied and not out.tag_filter_fallback
    assert out.candidates[0].requirement.asvs_id.startswith("v5.0.0-1.1.")