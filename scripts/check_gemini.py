from google import genai
from securespec.config import settings


def main():
    key = settings.gemini_api_key.get_secret_value()

    client = genai.Client(api_key=key)

    print("\nAvailable Gemini models:\n")

    for model in client.models.list():
        actions = getattr(model, "supported_actions", []) or []

        if "generateContent" in actions:
            print(model.name)


if __name__ == "__main__":
    main()