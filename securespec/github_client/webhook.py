"""Webhook signature check (X-Hub-Signature-256). Every event must pass this before it is trusted."""
import hashlib
import hmac
from typing import Optional, Union


def verify_webhook_signature(secret: Union[str, bytes], body: bytes, signature_header: Optional[str]) -> bool:
    if not secret or not signature_header or not signature_header.startswith("sha256="):
        return False
    key = secret.encode() if isinstance(secret, str) else secret
    expected = "sha256=" + hmac.new(key, body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature_header.strip())
