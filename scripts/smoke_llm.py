from pydantic import BaseModel

from securespec.llm import generate_structured


class Answer(BaseModel):
    answer: int


if __name__ == "__main__":
    result = generate_structured(
        "What is 2+5?",
        Answer
    )

    print(result)
    print("Answer:", result.answer)

    assert result.answer == 7