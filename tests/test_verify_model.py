"""The Gemini adapter, exercised against the REAL google-genai types with a fake client (no network, no key)."""
from types import SimpleNamespace

import pytest
from google.genai import types

from securespec.verify.agent import TOOLS
from securespec.verify.model import GeminiAgentModel, ModelError, Reply, ToolCall


class FakeClient:
    def __init__(self, response=None, error=None):
        self.calls, self.closed = [], False
        self._r, self._e = response, error
        self.models = SimpleNamespace(generate_content=self._gen)

    def _gen(self, **kw):
        self.calls.append(kw)
        if self._e:
            raise self._e
        return self._r

    def close(self):
        self.closed = True


def response(calls=(), text="", usage=None):
    fcs = [types.FunctionCall(name=n, args=a) for n, a in calls]
    content = types.Content(role="model", parts=[types.Part(function_call=f) for f in fcs] or [types.Part(text=text)])
    return SimpleNamespace(candidates=[SimpleNamespace(content=content)], function_calls=fcs or None, text=text,
                           usage_metadata=usage or types.GenerateContentResponseUsageMetadata(
                               prompt_token_count=100, candidates_token_count=20, thoughts_token_count=30, cached_content_token_count=10))


def model_with(client):
    m = GeminiAgentModel("gemini-test", api_key="k-secret-123")
    m._client = lambda timeout_s: client
    return m


def test_step_builds_a_valid_request_and_parses_calls_and_usage():
    c = FakeClient(response([("get_file", {"path": "a.py"})]))
    history = [{"role": "user", "text": "hello"}]
    reply = model_with(c).step("sys", history, TOOLS, ["get_file", "submit_finding"], 30)
    assert reply.calls == [ToolCall("get_file", {"path": "a.py"}, None)] and c.closed
    assert (reply.usage.input_tokens, reply.usage.output_tokens, reply.usage.cached_tokens) == (100, 50, 10)   # thinking counts as output
    cfg = c.calls[0]["config"]
    assert cfg.tool_config.function_calling_config.mode == types.FunctionCallingConfigMode.ANY
    assert cfg.tool_config.function_calling_config.allowed_function_names == ["get_file", "submit_finding"]
    assert cfg.automatic_function_calling.disable is True
    assert {d.name for d in cfg.tools[0].function_declarations} == {t.name for t in TOOLS}


def test_next_turn_replays_the_models_own_content_and_tool_results():
    first = model_with(FakeClient(response([("get_file", {"path": "a.py"})]))).step("s", [{"role": "user", "text": "q"}], TOOLS, ["get_file"], 30)
    c = FakeClient(response([("submit_finding", {"verdict": "Insufficient Evidence", "kind": "presence", "explanation": "x"})]))
    history = [{"role": "user", "text": "q"}, {"role": "model", "reply": first},
               {"role": "tool", "results": [(first.calls[0], "<<<DATA n result>>>\n1| x\n<<<END n>>>")]}]
    model_with(c).step("s", history, TOOLS, ["submit_finding"], 30)
    sent = c.calls[0]["contents"]
    assert sent[1] is first.raw and sent[2].parts[0].function_response.name == "get_file"


def test_provider_errors_never_leak_their_text_or_the_key():
    c = FakeClient(error=RuntimeError("401 bad key k-secret-123 at https://x?key=k-secret-123"))
    with pytest.raises(ModelError) as e:
        model_with(c).step("s", [{"role": "user", "text": "q"}], TOOLS, ["get_file"], 30)
    assert "k-secret-123" not in str(e.value) and "RuntimeError" in str(e.value) and c.closed


def test_missing_key_fails_loudly_without_a_network_call():
    m = GeminiAgentModel("gemini-test", api_key="")
    with pytest.raises(ModelError, match="GEMINI_API_KEY is not set"):
        m.step("s", [{"role": "user", "text": "q"}], TOOLS, ["get_file"], 30)


def test_judge_parses_json_and_reports_usage():
    from securespec.verify.agent import VerifierAnswer
    ans = '{"own_verdict": "Satisfied", "cited_lines_support_claim": true, "reason": "ok"}'
    out, usage = model_with(FakeClient(response(text=ans))).judge("s", "p", VerifierAnswer, 30)
    assert out.own_verdict == "Satisfied" and usage.input_tokens == 100
    with pytest.raises(ModelError):
        model_with(FakeClient(response(text="not json"))).judge("s", "p", VerifierAnswer, 30)


def test_reply_default_is_empty():
    assert Reply().calls == []


def test_failure_description_has_only_class_code_and_status_never_the_message():
    from securespec.verify.model import describe_failure

    class ClientError(Exception):
        code, status = 404, "NOT_FOUND"
        message = "models/x is not found; key AIzaSECRET"
    assert describe_failure(ClientError("AIzaSECRET")) == "ClientError 404 NOT_FOUND"
    assert "AIza" not in describe_failure(ClientError("AIzaSECRET"))
    assert describe_failure(ValueError("boom")) == "ValueError"
