"""The AI-rater agreement tools: kappa arithmetic and a blind, reproducible sample (no model calls)."""
import pytest

from scripts.compute_kappa import cohen_kappa, percent_agreement
from scripts.rate_with_gemini import build_prompt
from scripts.rating_sample import draw, load_pool, render_part_a


def test_percent_agreement_and_kappa_known_values():
    a = [True, True, False, False]
    assert percent_agreement(a, a) == 1.0 and cohen_kappa(a, a) == 1.0
    b = [True, False, True, False]                       # agree on 2 of 4, chance agreement 0.5 -> kappa 0
    assert percent_agreement(a, b) == 0.5 and cohen_kappa(a, b) == pytest.approx(0.0)
    c = [False, False, True, True]                       # complete disagreement -> kappa -1
    assert cohen_kappa(a, c) == pytest.approx(-1.0)
    # worked example: 20 items, both say yes on 15, both no on 3, e1 yes/e2 no on 1, e1 no/e2 yes on 1: po 0.9, pe 0.8*0.8+0.2*0.2... = 0.68
    x = [True] * 15 + [False] * 3 + [True] + [False]
    y = [True] * 15 + [False] * 3 + [False] + [True]
    assert percent_agreement(x, y) == pytest.approx(0.9)
    assert cohen_kappa(x, y) == pytest.approx((0.9 - 0.68) / (1 - 0.68))


def test_kappa_is_undefined_not_a_crash_when_a_label_never_varies():
    assert cohen_kappa([True, True, True], [True, True, True]) is None
    with pytest.raises(ValueError):
        percent_agreement([], [])


def _cache(n_desc=4):
    judge = {}
    for d in range(n_desc):
        judge[f"drv-{d:02d}|aa|bb"] = {"judgements": {
            f"v5.0.0-1.{i}.1": {"asvs_id": f"v5.0.0-1.{i}.1", "applies": i % 2 == 0, "reason": "SECRET-REASON",
                                "trigger_phrase": "SECRET QUOTE" if i % 2 == 0 else "", "phrase_valid": i % 2 == 0}
            for i in range(1, 7)}, "unjudged": [], "warnings": []}
    return {"caps": {}, "judge": judge}


def test_sample_is_reproducible_stratified_and_honours_exclusions():
    desc = {f"drv-{d:02d}": f"description {d}" for d in range(4)}
    pool = load_pool(_cache(), desc, exclude={("drv-00", "v5.0.0-1.2.1")})
    assert ("drv-00", "v5.0.0-1.2.1") not in {(r["desc_id"], r["asvs_id"]) for r in pool}
    s1, s2, s3 = draw(pool, 10, seed=4009), draw(pool, 10, seed=4009), draw(pool, 10, seed=1)
    assert s1 == s2 and s1 != s3
    assert sum(r["applies"] for r in s1) == 5 and len(s1) == 10
    assert [r["sample_no"] for r in s1] == list(range(1, 11))


def test_part_a_sheet_and_prompt_show_no_judge_answer_quote_or_gold():
    desc = {f"drv-{d:02d}": f"description {d}" for d in range(4)}
    sample = draw(load_pool(_cache(), desc, set()), 6, seed=7)
    items = [{"sample_no": r["sample_no"], "asvs_id": r["asvs_id"], "description": desc[r["desc_id"]], "requirement_text": "Verify that X."}
             for r in sample]
    sheet = render_part_a(items)
    assert "SECRET" not in sheet and "applies" not in sheet.lower() and "gold" not in sheet.lower() and "drv-" not in sheet
    assert "SECRET" not in build_prompt("a", items[0], "Rate it.")
    b = build_prompt("b", {**items[0], "quote": "a quoted phrase"}, "Rate it.")
    assert "a quoted phrase" in b
