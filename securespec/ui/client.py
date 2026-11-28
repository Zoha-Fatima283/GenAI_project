"""HTTP client for the Ship It? API, used by the Streamlit interface.

Errors are turned into ApiError with a short, safe message. Response bodies are never echoed blindly: only the
API's own `detail` field is shown, and it is length-capped.
"""
import os
from typing import Any

import httpx


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _detail(resp: httpx.Response) -> str:
    try:
        d = resp.json().get("detail")
    except Exception:
        d = None
    if isinstance(d, list):                                   # pydantic validation errors
        d = "; ".join(str(x.get("msg", "invalid input")).removeprefix("Value error, ") for x in d if isinstance(x, dict))
    return str(d or f"unexpected response ({resp.status_code})")[:500]


class ApiClient:
    def __init__(self, base_url: str, api_key: str = "", timeout: float = 30.0,
                 transport: httpx.BaseTransport | None = None):
        self._http = httpx.Client(base_url=base_url.rstrip("/"), timeout=httpx.Timeout(timeout, connect=5.0),
                                  headers={"X-API-Key": api_key} if api_key else {}, transport=transport)

    @classmethod
    def from_env(cls) -> "ApiClient":
        return cls(os.environ.get("SHIPIT_API_URL", "http://127.0.0.1:8000"), os.environ.get("SERVICE_API_KEY", ""))

    def _request(self, method: str, path: str, **kw: Any) -> httpx.Response:
        try:
            resp = self._http.request(method, path, **kw)
        except httpx.TimeoutException:
            raise ApiError(0, "the analysis service did not answer in time")
        except httpx.HTTPError:
            raise ApiError(0, "cannot reach the analysis service")
        if resp.status_code == 401:
            raise ApiError(401, "the interface is not authorised to use the analysis service (check SERVICE_API_KEY)")
        if resp.status_code >= 400:
            raise ApiError(resp.status_code, _detail(resp))
        return resp

    def health(self) -> bool:
        try:
            return self._http.get("/health").status_code == 200
        except httpx.HTTPError:
            return False

    def create_run(self, description: str, code: str | None, pr_url: str | None, level: int,
                   assumptions: list[str], post_review: bool = False) -> str:
        body: dict[str, Any] = {"feature_description": description, "target_level": level, "assumptions": assumptions}
        body["code" if code else "pr_url"] = code or pr_url
        if post_review:
            body["post_review"] = True
        return self._request("POST", "/runs", json=body).json()["id"]

    def get_run(self, run_id: str) -> dict[str, Any]:
        return self._request("GET", f"/runs/{run_id}").json()

    def edit(self, run_id: str, action: str, asvs_id: str) -> dict[str, Any]:
        return self._request("POST", f"/runs/{run_id}/edit", json={"action": action, "asvs_id": asvs_id}).json()

    def confirm(self, run_id: str, asvs_ids: list[str]) -> dict[str, Any]:
        return self._request("POST", f"/runs/{run_id}/confirm", json={"asvs_ids": asvs_ids}).json()

    def report(self, run_id: str) -> dict[str, Any]:
        return self._request("GET", f"/runs/{run_id}/report").json()

    def report_markdown(self, run_id: str) -> str:
        return self._request("GET", f"/runs/{run_id}/report", params={"format": "markdown"}).text

    def delete_run(self, run_id: str) -> None:
        self._request("DELETE", f"/runs/{run_id}")

    def feedback(self, run_id: str, asvs_id: str, label: str, comment: str = "") -> None:
        self._request("POST", f"/runs/{run_id}/feedback", json={"asvs_id": asvs_id, "label": label, "comment": comment})

    def list_runs(self, limit: int = 30) -> list[dict[str, Any]]:
        return self._request("GET", "/runs", params={"limit": limit}).json()

    def stats(self) -> dict[str, Any]:
        return self._request("GET", "/stats").json()
