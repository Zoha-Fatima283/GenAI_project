
"""Structured LLM calls: JSON schema mode, one retry with the error, then fail loudly."""

from typing import Callable, Optional, Type, TypeVar

from pydantic import BaseModel, ValidationError
from securespec.config import settings

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    pass


def _call_gemini(
    prompt: str,
    system: str,
    schema: Type[BaseModel],
    model: str
) -> str:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=settings.gemini_api_key)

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

    return resp.text


def generate_structured(
    prompt: str,
    schema: Type[T],
    system: str = "",
    call: Optional[Callable] = None,
    model: Optional[str] = None
) -> T:

    call = call or _call_gemini
    model = model or settings.llm_model

    last_error = ""

    for attempt in range(2):
        p = prompt if attempt == 0 else (
            f"{prompt}\n\nYour previous output was invalid: "
            f"{last_error}\nReturn valid JSON only."
        )

        text = call(p, system, schema, model)

        try:
            return schema.model_validate_json(text)
        except ValidationError as e:
            last_error = str(e)[:500]

    raise LLMError(f"invalid output after retry: {last_error}")
