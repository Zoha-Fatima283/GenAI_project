from types import SimpleNamespace as NS

from securespec.classify import classify_candidates
from securespec.judge import Judgement, JudgeResult
from securespec.schemas import AsvsRequirement, ReqClass

CAPS = ["object_access_by_id"]


def cand(i, level=1, tags=("object_access_by_id",), verif="code"):
    return NS(requirement=AsvsRequirement(asvs_id=i, chapter="C", section="S", text=f"req {i}",
                                          level=level, capability_tags=list(tags), verifiability=verif))


def judged(**by_id):
    """judged(a=dict(applies=True, phrase_valid=True)) -> JudgeResult"""
    js = {}
    for i, kw in by_id.items():
        base = dict(asvs_id=i, applies=True, reason="why", trigger_phrase="the phrase", phrase_valid=True)
        base.update(kw)
        js[i] = Judgement(**base)
    return JudgeResult(judgements=js)


def run(cands, j, **kw):
    return {d.requirement.asvs_id: d for d in classify_candidates(cands, j, CAPS, **kw)}


def test_mandatory_when_all_rules_hold():
    d = run([cand("a")], judged(a={}))["a"]
    assert d.cls == ReqClass.MANDATORY and d.trigger_phrase == "the phrase"


def test_level_above_target_is_recommended_and_target_level_2_allows_it():
    c, j = [cand("a", level=2)], judged(a={})
    assert run(c, j)["a"].cls == ReqClass.RECOMMENDED
    assert run(c, j, target_level=2)["a"].cls == ReqClass.MANDATORY


def test_configuration_verifiability_is_recommended():
    assert run([cand("a", verif="configuration")], judged(a={}))["a"].cls == ReqClass.RECOMMENDED


def test_process_only_is_not_applicable():
    d = run([cand("a", verif="process")], judged(a={}))["a"]
    assert d.cls == ReqClass.NOT_APPLICABLE and "Process-only" in d.reason


def test_no_capability_overlap_is_recommended():
    assert run([cand("a", tags=("file_upload",))], judged(a={}))["a"].cls == ReqClass.RECOMMENDED


def test_invalid_phrase_is_recommended_and_phrase_not_stored():
    d = run([cand("a")], judged(a=dict(phrase_valid=False)))["a"]
    assert d.cls == ReqClass.RECOMMENDED and d.trigger_phrase == ""


def test_judge_says_no_is_not_applicable():
    assert run([cand("a")], judged(a=dict(applies=False, phrase_valid=False)))["a"].cls == ReqClass.NOT_APPLICABLE


def test_unjudged_is_recommended_never_mandatory():
    assert run([cand("a")], JudgeResult())["a"].cls == ReqClass.RECOMMENDED


def test_cap_keeps_top_ranked_and_demotes_the_rest():
    ids = [f"r{n:02d}" for n in range(15)]
    out = classify_candidates([cand(i) for i in ids], judged(**{i: {} for i in ids}), CAPS)
    mand = [d.requirement.asvs_id for d in out if d.cls == ReqClass.MANDATORY]
    assert mand == ids[:12]
    demoted = [d for d in out if d.requirement.asvs_id in ids[12:]]
    assert all(d.cls == ReqClass.RECOMMENDED and "cap" in d.reason for d in demoted)


def test_output_is_ordered_by_class():
    out = classify_candidates([cand("n", verif="process"), cand("r", level=3), cand("m")],
                              judged(n={}, r={}, m={}), CAPS)
    assert [d.cls for d in out] == [ReqClass.MANDATORY, ReqClass.RECOMMENDED, ReqClass.NOT_APPLICABLE]