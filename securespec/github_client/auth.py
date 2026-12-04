"""Token providers. A fine-grained PAT is allowed during early development (proposal 4.5);
the GitHub App flow (JWT, then a short-lived installation token) is ready for when the App is registered."""
import time
from collections.abc import Callable
from datetime import datetime
from typing import Protocol

import httpx

API_URL = "https://api.github.com"
# Least privilege: the installation token is requested with only what the product needs.
APP_PERMISSIONS = {"contents": "read", "metadata": "read", "pull_requests": "write"}


class TokenProvider(Protocol):
    def token(self) -> str: ...


class StaticTokenProvider:
    def __init__(self, token: str):
        if not token or not token.strip():
            raise ValueError("no GitHub token configured (set GITHUB_TOKEN)")
        self._token = token.strip()

    def token(self) -> str:
        return self._token

    def __repr__(self) -> str:
        return "StaticTokenProvider(token=***)"


class AppTokenProvider:
    """Exchanges an App JWT for an installation token and caches it until shortly before it expires."""

    def __init__(self, app_id: str, private_key_pem: str, installation_id: int, *, base_url: str = API_URL,
                 transport: httpx.BaseTransport | None = None, clock: Callable[[], float] = time.time):
        if not app_id or not private_key_pem or not installation_id:
            raise ValueError("app_id, private key and installation id are required")
        self._app_id, self._key, self._installation = str(app_id), private_key_pem, int(installation_id)
        self._base = base_url.rstrip("/")
        self._transport, self._clock = transport, clock
        self._cached: str | None = None
        self._expires = 0.0

    def __repr__(self) -> str:
        return f"AppTokenProvider(app_id={self._app_id!r}, installation_id={self._installation})"

    def _jwt(self) -> str:
        import jwt  # PyJWT[crypto]; imported lazily so PAT-only setups do not need it
        now = int(self._clock())
        return jwt.encode({"iat": now - 60, "exp": now + 9 * 60, "iss": self._app_id}, self._key, algorithm="RS256")

    def token(self) -> str:
        if self._cached and self._clock() < self._expires - 60:
            return self._cached
        with httpx.Client(timeout=20.0, transport=self._transport) as http:
            resp = http.post(f"{self._base}/app/installations/{self._installation}/access_tokens",
                             headers={"Authorization": f"Bearer {self._jwt()}", "Accept": "application/vnd.github+json",
                                      "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "ship-it-security-review"},
                             json={"permissions": APP_PERMISSIONS})
        if resp.status_code != 201:
            raise RuntimeError(f"could not get a GitHub installation token (status {resp.status_code})")
        data = resp.json()
        self._cached = data["token"]
        self._expires = datetime.fromisoformat(data["expires_at"].replace("Z", "+00:00")).timestamp()
        return self._cached


def installation_id_from(value) -> int | None:
    """GITHUB_INSTALLATION_ID as text: digits -> int, anything else (empty, junk) -> None, so the PAT is used."""
    s = str(value or "").strip()
    return int(s) if s.isdigit() and int(s) > 0 else None


def build_token_provider(settings, installation_id: int | None = None) -> TokenProvider:
    """App credentials when configured and an installation id is known, otherwise the PAT.
    Reads settings by attribute so it works with the current config.py and with the App fields added later."""
    app_id = getattr(settings, "github_app_id", "") or ""
    key_path = getattr(settings, "github_private_key_path", "") or ""
    if app_id and key_path and installation_id:
        with open(key_path, encoding="utf-8") as fh:
            return AppTokenProvider(app_id, fh.read(), installation_id)
    pat = getattr(settings, "github_token", "")
    return StaticTokenProvider(pat.get_secret_value() if hasattr(pat, "get_secret_value") else str(pat or ""))
