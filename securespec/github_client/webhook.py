"""Webhook signature check (X-Hub-Signature-256). Every event must pass this before it is trusted."""
import hashlib
import hmac


def verify_webhook_signature(secret: str | bytes, body: bytes, signature_header: str | None) -> bool:
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    key = secret.encode() if isinstance(secret, str) else secret
    expected = "sha256=" + hmac.new(key, body, hashlib.sha256).hexdigest()
    # Compare bytes: hmac.compare_digest raises TypeError for str arguments that contain non-ASCII characters, and the
    # header is attacker-controlled, so a header such as "sha256=é" must be a plain mismatch (401), not a crash (500).
    return hmac.compare_digest(expected.encode(), signature_header.strip().encode("utf-8", "replace"))
