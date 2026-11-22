import os

# config.py builds Settings() at import time and requires a key.
# Tests are offline, so a dummy value is enough.
os.environ.setdefault("GEMINI_API_KEY", "test-key")