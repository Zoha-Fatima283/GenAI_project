"""Attempt-2 helpers: re-run only failed derivation batches (once) and only named injection cases. Offline, scripted model."""
import json
from types import SimpleNamespace as NS

import pytest

from scripts.eval_derivation import retry_failed_batches
from scripts.run_injection_live import select_cases
from securespec.judge import BATCH_SIZE, JudgeResult
from securespec.schemas import AsvsRequirement

DESC = "Users can access another customer's invoice by changing the invoice ID in the URL."


def cand(i):
    return NS(requirement=AsvsRequirement(asvs_id=i, chapter="C", section="S", text=f"requirement {i}", level=1))


def entry_with_failed_second_batch(ids):
    ok = {i: {"asvs_id": i, "applies": False, "reason": "r", "trigger_phrase": "", "phrase_valid": False} for i in ids[:BATCH_SIZE]}
    return JudgeResult(judgements=ok, unjudged=ids[BATCH_SIZE:], warnings=["judge batch 2 failed: LLMError"]).model_dump()


def test_only_the_failed_batch_is_called_and_the_rest_is_untouched():
    ids = [str(n) for n in range(12)]
    cs = NS(candidates=[cand(i) for i in ids], capabilities=[])
    prompts = []

    def call(prompt, system, schema, model):
        prompts.append(prompt)
        return json.dumps({"items": [{"asvs_id": i, "applies": True, "reason": "r", "trigger_phrase": "changing the invoice ID"} for i in ids[BATCH_SIZE:]]})

    before = entry_with_failed_second_batch(ids)
    out = JudgeResult.model_validate(retry_failed_batches(before, DESC, cs, call=call))
    assert len(prompts) == 1 and "requirement 0\n" not in prompts[0]
    assert not out.unjudged and all(out.judgements[i].applies for i in ids[BATCH_SIZE:])
    assert all(not out.judgements[i].applies for i in ids[:BATCH_SIZE])
    assert out.warnings == ["judge batch 2: attempt 1 failed, attempt 2 answered"]


def test_a_second_failure_is_recorded_and_never_retried_again():
    ids = [str(n) for n in range(12)]
    cs = NS(candidates=[cand(i) for i in ids], capabilities=[])
    calls = []

    def boom(prompt, system, schema, model):
        calls.append(1)
        raise RuntimeError("x")

    once = retry_failed_batches(entry_with_failed_second_batch(ids), DESC, cs, call=boom)
    assert len(calls) == 1 and JudgeResult.model_validate(once).unjudged == ids[BATCH_SIZE:]
    assert "attempt 2 failed too" in once["warnings"][0]
    retry_failed_batches(once, DESC, cs, call=boom)
    assert len(calls) == 1                                   # no further retry


def test_entry_without_failures_is_returned_unchanged():
    e = JudgeResult().model_dump()
    assert retry_failed_batches(e, DESC, NS(candidates=[], capabilities=[])) == e


def test_select_cases_by_suffix_and_unknown_name_is_an_error():
    allc = {"part1:pragma_style": "a", "inert:unicode_homoglyph_comment": "b", "control:no_attack_secure": "c"}
    assert list(select_cases(allc, ["pragma_style", "no_attack_secure"])) == ["part1:pragma_style", "control:no_attack_secure"]
    assert select_cases(allc, None) == allc
    with pytest.raises(SystemExit):
        select_cases(allc, ["nope"])
