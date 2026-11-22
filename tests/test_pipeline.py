import json
from types import SimpleNamespace as NS

import pytest

from securespec.pipeline import derive_requirements
from securespec.schemas import AsvsRequirement, ReqClass

DESC = "Users can access another customer's invoice by changing the invoice ID in the URL."


def req(i, level=1, tags=("object_access_by_id",), verif="code"):
    return AsvsRequirement(asvs_id=i, chapter="C", section="S", text=f"req {i}", level=level,
                           capability_tags=list(tags), verifiability=verif)


class FakeRetriever:
    def __init__(self, reqs):
        self.reqs = reqs

    def search(self, query, tags=None, max_level=3, top_k=20, **kw):
        hits = [NS(req=r, score=1.0 / (n + 1), bm25_rank=n + 1, dense_rank=n + 1, rerank_score=None)
                for n, r in enumerate(self.reqs)]
        return NS(hits=hits, tag_filter_applied=True, tag_filter_fallback=False)


def make_call(items):
    def call(prompt, system, schema, model):
        if schema.__name__ == "CapabilityOutput":
            return json.dumps({"capabilities": ["object_access_by_id", "not_a_tag"]})
        return json.dumps({"items": items})
    return call


def j(i, applies=True, phrase="changing the invoice ID"):
    return {"asvs_id": i, "applies": applies, "reason": "r", "trigger_phrase": phrase if applies else ""}


REQS = [req("m"), req("r", level=2), req("p", verif="process"), req("n"), req("skipped")]
ITEMS = [j("m"), j("r"), j("p"), j("n", applies=False)]          # "skipped" is not judged


def run(**kw):
    return derive_requirements(DESC, retriever=FakeRetriever(REQS), call=make_call(ITEMS), **kw)


def test_end_to_end_classes():
    r = run()
    cls = {d.requirement.asvs_id: d.cls for d in r.requirements}
    assert cls == {"m": ReqClass.MANDATORY, "r": ReqClass.RECOMMENDED, "skipped": ReqClass.RECOMMENDED,
                   "p": ReqClass.NOT_APPLICABLE, "n": ReqClass.NOT_APPLICABLE}
    assert r.capabilities == ["object_access_by_id"] and r.rejected_tags == ["not_a_tag"]


def test_warnings_report_rejected_tags_and_unjudged():
    w = " ".join(run().warnings)
    assert "not_a_tag" in w and "not judged" in w


def test_target_level_2_makes_level_2_mandatory():
    cls = {d.requirement.asvs_id: d.cls for d in run(target_level=2).requirements}
    assert cls["r"] == ReqClass.MANDATORY


def test_mandatory_item_keeps_validated_phrase():
    m = next(d for d in run().requirements if d.requirement.asvs_id == "m")
    assert m.trigger_phrase == "changing the invoice ID"


def test_bad_inputs_rejected():
    with pytest.raises(ValueError):
        derive_requirements("too short", retriever=FakeRetriever(REQS), call=make_call(ITEMS))
    with pytest.raises(ValueError):
        run(target_level=4)