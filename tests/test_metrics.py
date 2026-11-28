from types import SimpleNamespace as NS

import pytest

from securespec.metrics import (
    citation_correctness,
    class_accuracy,
    cohen_kappa,
    item_f1,
    prf,
    recall_at_k,
    set_counts,
    valid_id_rate,
)


def test_recall_at_k():
    assert recall_at_k({"a", "b"}, ["a", "x", "b"], 2) == 0.5
    assert recall_at_k({"a", "b"}, ["a", "x", "b"], 3) == 1.0
    with pytest.raises(ValueError):
        recall_at_k(set(), ["a"], 5)


def test_set_counts_and_prf():
    assert set_counts({"a", "b", "c"}, {"b", "c", "d"}) == (2, 1, 1)
    p, r, f = prf(2, 1, 1)
    assert round(p, 3) == round(r, 3) == round(f, 3) == 0.667
    assert prf(0, 0, 0) == (0.0, 0.0, 0.0)


def test_item_f1_empty_both_is_perfect():
    assert item_f1(set(), set()) == 1.0
    assert item_f1({"a"}, set()) == 0.0
    assert item_f1({"a"}, {"a"}) == 1.0


def test_class_accuracy_only_counts_overlap():
    # a correct (M/M), b wrong (pred M, gold R), c ignored (not predicted), d ignored (not gold)
    assert class_accuracy({"a", "b", "d"}, set(), {"a"}, {"b", "c"}) == (1, 2)


def test_cohen_kappa_known_values():
    assert cohen_kappa([1, 1, 0, 0], [1, 0, 0, 0]) == pytest.approx(0.5)
    assert cohen_kappa([1, 0, 1], [1, 0, 1]) == 1.0
    assert cohen_kappa(["x", "x"], ["x", "x"]) == 1.0
    with pytest.raises(ValueError):
        cohen_kappa([], [])


def test_valid_id_rate_counts_unknown_ids():
    r = NS(judgements={"a": 1, "b": 2},
           warnings=["unknown id ignored: x", "duplicate judgement ignored: a"])
    assert valid_id_rate([r]) == 0.75
    assert valid_id_rate([NS(judgements={}, warnings=[])]) == 1.0


def test_citation_correctness_only_counts_applicable():
    j = lambda applies, ok: NS(applies=applies, phrase_valid=ok)
    r = NS(judgements={"a": j(True, True), "b": j(True, False), "c": j(False, False)}, warnings=[])
    assert citation_correctness([r]) == 0.5