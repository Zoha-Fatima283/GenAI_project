
"""Structured LLM calls: JSON schema mode, one retry with the error, then fail loudly."""

from collections.abc import Callable
from typing import TypeVar

from pydantic import BaseModel, ValidationError

from securespec.config import settings

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    pass


def _call_gemini(
    prompt: str,
    system: str,
    schema: type[BaseModel],
    model: str,
) -> str:
    from google import genai
    from google.genai import types

    api_key = settings.gemini_api_key.get_secret_value()
    if not api_key:
        raise LLMError("GEMINI_API_KEY is not set")
    client = genai.Client(
        api_key=api_key,
        http_options=types.HttpOptions(
            timeout=settings.llm_timeout_s * 1000,
            retry_options=types.HttpRetryOptions(
                attempts=settings.llm_max_attempts,
            ),
        ),
    )

    try:
        resp = client.models.generate_content(
            model=model,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=system or None,
                response_mime_type="application/json",
                response_schema=schema,
                temperature=0,
            ),
        )

        if not resp.text:
            raise LLMError("Gemini returned an empty response.")

        return resp.text

    finally:
        client.close()
def generate_structured(
    prompt: str,
    schema: type[T],
    system: str = "",
    call: Callable | None = None,
    model: str | None = None,
) -> T:

    call = call or _call_gemini
    model = model or settings.llm_model

    last_error = ""

    for attempt in range(2):

        p = prompt if attempt == 0 else (
            f"{prompt}\n\n"
            f"Your previous output was invalid: {last_error}\n"
            "Return valid JSON only."
        )

        try:
            text = call(p, system, schema, model)

        except Exception as e:
            raise LLMError(
                f"LLM request failed: {type(e).__name__}: {e}"
            ) from e

        try:
            return schema.model_validate_json(text)

        except ValidationError as e:
            last_error = str(e)[:500]

    raise LLMError(
        f"Invalid output after retry: {last_error}"
    )