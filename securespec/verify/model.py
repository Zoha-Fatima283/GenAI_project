"""The only place that talks to a model provider for verification. Everything else uses the AgentModel protocol, so the
agent loop is tested offline with a scripted fake and the Gemini adapter is a thin translation layer.

SECURITY: the API key is read here, used for the client and never logged or put in an error message. Provider
exceptions are re-raised as ModelError(type name only) because their text can contain request details.
"""
import logging
from dataclasses import dataclass, field
from typing import Any, Protocol

from pydantic import BaseModel

from securespec.config import settings
from securespec.verify.budget import Usage

log = logging.getLogger(__name__)


def describe_failure(e: Exception) -> str:
    """Class name plus, for Google API errors, only the numeric HTTP code and the short status word (e.g. 404 NOT_FOUND).
    Never the message or details: those can echo request content."""
    parts = [type(e).__name__]
    code, status = getattr(e, "code", None), getattr(e, "status", None)
    if isinstance(code, int):
        parts.append(str(code))
    if isinstance(status, str) and status.replace("_", "").isalpha() and len(status) <= 40:
        parts.append(status)
    return " ".join(parts)


class ModelError(Exception):
    pass


@dataclass
class ToolCall:
    name: str
    args: dict[str, Any]
    id: str | None = None


@dataclass
class Reply:
    calls: list[ToolCall] = field(default_factory=list)
    text: str = ""
    usage: Usage = field(default_factory=Usage)
    raw: Any = None                      # provider object replayed verbatim next turn (keeps Gemini thought signatures)


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]           # JSON schema


class AgentModel(Protocol):
    def step(self, system: str, history: list[dict], tools: list[ToolSpec], allowed: list[str], timeout_s: float) -> Reply: ...

    def judge(self, system: str, prompt: str, schema: type[BaseModel], timeout_s: float) -> tuple[BaseModel, Usage]: ...


def _usage(meta: Any) -> Usage:
    if meta is None:
        return Usage()
    g = lambda n: int(getattr(meta, n, 0) or 0)           # noqa: E731
    return Usage(input_tokens=g("prompt_token_count") + g("tool_use_prompt_token_count"),
                 output_tokens=g("candidates_token_count") + g("response_token_count") + g("thoughts_token_count"), cached_tokens=g("cached_content_token_count"))


class GeminiAgentModel:
    """Gemini 3 function calling driven by hand (automatic calling off) so every tool call is bounded and logged."""

    def __init__(self, model: str, api_key: str | None = None, judge_model: str | None = None):
        self.model = model
        self.judge_model = judge_model or model
        self._key = api_key if api_key is not None else settings.gemini_api_key.get_secret_value()

    def _client(self, timeout_s: float):
        from google import genai
        from google.genai import types
        if not self._key:
            raise ModelError("GEMINI_API_KEY is not set")
        return genai.Client(api_key=self._key, http_options=types.HttpOptions(
            timeout=int(max(1.0, timeout_s) * 1000), retry_options=types.HttpRetryOptions(attempts=2)))

    def step(self, system, history, tools, allowed, timeout_s):
        from google.genai import types
        contents = []
        for turn in history:
            if turn["role"] == "user":
                contents.append(types.Content(role="user", parts=[types.Part(text=turn["text"])]))
            elif turn["role"] == "model":
                contents.append(turn["reply"].raw)
            else:
                contents.append(types.Content(role="user", parts=[
                    types.Part.from_function_response(name=c.name, response={"result": out}) for c, out in turn["results"]]))
        decls = [types.FunctionDeclaration(name=t.name, description=t.description, parameters_json_schema=t.parameters) for t in tools]
        cfg = types.GenerateContentConfig(
            system_instruction=system, tools=[types.Tool(function_declarations=decls)],
            tool_config=types.ToolConfig(function_calling_config=types.FunctionCallingConfig(
                mode=types.FunctionCallingConfigMode.ANY, allowed_function_names=allowed)),
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True))
        try:
            client = self._client(timeout_s)
            try:
                resp = client.models.generate_content(model=self.model, contents=contents, config=cfg)
            finally:
                client.close()
        except ModelError:
            raise
        except Exception as e:
            why = describe_failure(e)
            log.warning("model step failed: %s", why)
            raise ModelError(f"model call failed ({why})") from None
        cand = (resp.candidates or [None])[0]
        content = getattr(cand, "content", None)
        calls = [ToolCall(name=fc.name, args=dict(fc.args or {}), id=getattr(fc, "id", None))
                 for fc in (resp.function_calls or [])]
        return Reply(calls=calls, text=(resp.text or "") if not calls else "", usage=_usage(resp.usage_metadata), raw=content)

    def judge(self, system, prompt, schema, timeout_s):
        from google.genai import types
        try:
            client = self._client(timeout_s)
            try:
                resp = client.models.generate_content(
                    model=self.judge_model, contents=prompt, config=types.GenerateContentConfig(
                        system_instruction=system, response_mime_type="application/json", response_schema=schema))
            finally:
                client.close()
            return schema.model_validate_json(resp.text or ""), _usage(resp.usage_metadata)
        except ModelError:
            raise
        except Exception as e:
            why = describe_failure(e)
            log.warning("model judge failed: %s", why)
            raise ModelError(f"model call failed ({why})") from None
