
import pytest
from pydantic import BaseModel

from securespec.llm import LLMError, generate_structured


class Out(BaseModel):
    x: int


def test_retry_then_success():
    outputs = iter(["not json", '{"x": 3}'])

    result = generate_structured(
        "p",
        Out,
        call=lambda *a: next(outputs)
    )

    assert result.x == 3


def test_fails_after_retry():
    with pytest.raises(LLMError):
        generate_structured(
            "p",
            Out,
            call=lambda *a: "bad"
        )
