"""Check which Gemini models this key can really use. Lists the models, then sends one tiny request to each model the app is
configured with (plus two common fallbacks). Prints only ok / HTTP code + status, never the key or any error message."""
import time

from google import genai
from google.genai import types

from securespec.config import settings
from securespec.verify.model import describe_failure

FALLBACKS = ("gemini-3.5-flash-lite", "gemini-3.5-flash", "gemini-3.1-flash-lite", "gemini-3.7-flash", "gemini-3.8-flash")


def main() -> int:
    client = genai.Client(api_key=settings.gemini_api_key.get_secret_value(), http_options=types.HttpOptions(timeout=30_000))
    print("\nAvailable Gemini models (generateContent):\n")
    for model in client.models.list():
        if "generateContent" in (getattr(model, "supported_actions", []) or []):
            print(" ", model.name)

    configured = [("LLM_MODEL", settings.llm_model), ("VERIFY_MODEL", settings.verify_model), ("VERIFIER_MODEL", settings.verifier_model)]
    seen: set[str] = set()
    print("\nOne tiny request per model:\n")
    for label, name in [*configured, *[("fallback", m) for m in FALLBACKS]]:
        if name in seen:
            continue
        seen.add(name)
        result, started = "", time.monotonic()
        for attempt in (1, 2):                                   # a 503 is Google being busy: one retry
            try:
                client.models.generate_content(model=name, contents="Reply with the single word: ok")
                result = "ok"
                break
            except Exception as e:  # noqa: BLE001 - report the class/code only
                result = "FAILED: " + describe_failure(e)
                if "503" not in result or attempt == 2:
                    break
                time.sleep(5)
        print(f"  {label:<15} {name:<28} {result}   ({time.monotonic() - started:.1f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
