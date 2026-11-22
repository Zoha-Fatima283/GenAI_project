import pytest

from securespec.pipeline import DerivationRun
from securespec.review import (MAX_CONFIRMED, confirm, confirmed_requirements, demote,
                               promote, remove)
from securespec.schemas import AsvsRequirement, DerivedRequirement, ReqClass


def dr(i, cls):
    r = AsvsRequirement(asvs_id=i, chapter="C", section="S", text=f"req {i}", level=1)
    return DerivedRequirement(requirement=r, cls=cls, reason="r", trigger_phrase="")


def make_run(**classes):
    return DerivationRun(description="a feature description", requirements=[
        dr(i, c) for i, c in classes.items()])


M, R, N = ReqClass.MANDATORY, ReqClass.RECOMMENDED, ReqClass.NOT_APPLICABLE


def classes(run):
    return [(d.requirement.asvs_id, d.cls) for d in run.requirements]


def test_promote_and_demote_move_items_and_log():
    run = make_run(a=M, b=R)
    promote(run, "b")
    assert classes(run) == [("a", M), ("b", M)]
    demote(run, "a")
    assert classes(run) == [("b", M), ("a", R)]
    assert [(e.action, e.asvs_id, e.from_cls, e.to_cls) for e in run.edit_log] == [
        ("promote", "b", "Recommended", "Mandatory"), ("demote", "a", "Mandatory", "Recommended")]


def test_not_applicable_cannot_be_promoted_or_confirmed():
    run = make_run(a=N)
    with pytest.raises(ValueError):
        promote(run, "a")
    with pytest.raises(ValueError):
        confirm(run, ["a"])
    assert not run.edit_log


def test_wrong_direction_and_unknown_ids_rejected():
    run = make_run(a=M, b=R)
    with pytest.raises(ValueError):
        promote(run, "a")
    with pytest.raises(ValueError):
        demote(run, "b")
    with pytest.raises(KeyError):
        remove(run, "zzz")


def test_remove_drops_item_and_keeps_log():
    run = make_run(a=M, b=R)
    remove(run, "b")
    assert classes(run) == [("a", M)]
    assert run.edit_log[0].action == "remove" and run.edit_log[0].to_cls is None
    with pytest.raises(KeyError):
        promote(run, "b")


def test_confirm_defaults_to_mandatory_only_and_is_idempotent():
    run = make_run(a=M, b=R)
    confirm(run)
    confirm(run)
    assert [d.requirement.asvs_id for d in confirmed_requirements(run)] == ["a"]
    assert len([e for e in run.edit_log if e.action == "confirm"]) == 1


def test_confirm_explicit_recommended_item_is_allowed():
    run = make_run(a=M, b=R)
    confirm(run, ["b"])
    assert [d.requirement.asvs_id for d in confirmed_requirements(run)] == ["b"]


def test_demote_clears_confirmation():
    run = make_run(a=M)
    confirm(run)
    demote(run, "a")
    assert confirmed_requirements(run) == []


def test_cap_on_mandatory_and_confirmed():
    run = make_run(**{f"m{n:02d}": M for n in range(MAX_CONFIRMED)}, extra=R)
    with pytest.raises(ValueError):
        promote(run, "extra")                      # 13th Mandatory
    run2 = make_run(**{f"r{n:02d}": R for n in range(MAX_CONFIRMED + 1)})
    with pytest.raises(ValueError):
        confirm(run2, [d.requirement.asvs_id for d in run2.requirements])
    assert confirmed_requirements(run2) == [] and not run2.edit_log   # nothing changed