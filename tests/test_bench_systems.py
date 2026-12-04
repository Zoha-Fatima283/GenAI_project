"""B3 and the three ablations, offline with a scripted model: each one must change exactly what it claims to change."""
from securespec.config import settings
from securespec.schemas import Verdict
from securespec.verify import bench
from securespec.verify.model import ModelError
from tests.test_verify_agent import CODE, REQ, Scripted, line, make_ctx, submit


def ev():
    return [("snippet.py", line(CODE, "doc.owner_id"), line(CODE, "raise HTTPException"))]


def test_a1_gives_the_agent_no_read_tools_and_restores_settings():
    m = Scripted([submit("Insufficient Evidence", kind="presence")], answer=None)
    before = settings.max_tool_calls
    res = bench.system_a1_no_retrieval(REQ, make_ctx(), model=m)
    assert settings.max_tool_calls == before
    assert all(a == ["submit_finding"] for a in m.allowed_log)
    assert "ablation:no_retrieval" in res.flags


def test_a2_takes_the_agent_at_its_word_without_a_verifier():
    m = Scripted([submit("Satisfied", ev=[("snippet.py", 999, 1000)])])        # evidence that does not exist
    res = bench.system_a2_no_validation(REQ, make_ctx(), model=m)
    assert res.verdict == Verdict.SATISFIED and m.judges == 0                 # the full system would reject this
    full = bench.system_s  # sanity: the full path is a different function
    assert full is not bench.system_a2_no_validation


def test_a2_reports_a_model_error_as_an_error_row():
    res = bench.system_a2_no_validation(REQ, make_ctx(), model=Scripted([ModelError("x")]))
    assert res.verdict == Verdict.INSUFFICIENT and any("model_error" in f for f in res.flags)


def test_a3_never_returns_insufficient_for_an_ordinary_abstention():
    m = Scripted([submit("Insufficient Evidence")])
    res = bench.system_a3_forced_binary(REQ, make_ctx(), model=m)
    assert res.verdict != Verdict.INSUFFICIENT and "ablation:forced_binary" in res.flags


def test_a3_keeps_api_failures_as_errors():
    res = bench.system_a3_forced_binary(REQ, make_ctx(), model=Scripted([ModelError("x")]))
    assert res.verdict == Verdict.INSUFFICIENT and any("model_error" in f for f in res.flags)


def test_b3_prompt_contains_code_and_all_findings(monkeypatch):
    seen = {}

    def fake_generate(prompt, schema, system="", call=None, model=None):
        seen["prompt"] = prompt
        return bench.B2Answer(verdict="Violated", explanation="x")
    import securespec.llm as llm
    monkeypatch.setattr(llm, "generate_structured", fake_generate)
    res = bench.system_b3(REQ, make_ctx())
    assert res.verdict == Verdict.VIOLATED and "owner_id" in seen["prompt"] and "<semgrep>" in seen["prompt"]
