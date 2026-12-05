"""Plain-language messages for the errors a user can meet. Nothing here shows an exception class name or raw text from
GitHub or from the model: the technical detail goes to the server log (with the run id), the user gets one short sentence."""
from securespec.context.tools import ToolError
from securespec.github_client import AuthError, GitHubError, NotFound

MSG_PR_NOT_FOUND = ("We could not find this pull request. Check the link, and check that the Ship It? GitHub App "
                    "is installed on the repository.")
MSG_REPO_NOT_ENABLED = "This repository is not enabled for Ship It?"
MSG_GITHUB_DOWN = "GitHub did not answer. Try again in a few minutes."
MSG_MODEL_BUSY = "The AI service is busy or its daily limit is used up. Nothing was verified; try again later."
MSG_TIMEOUT = "the run timed out"
MSG_INTERNAL = "internal error; see the server log"

_MODEL_BUSY_CODES = {429, 500, 502, 503, 504}
_MODEL_BUSY_STATUS = {"RESOURCE_EXHAUSTED", "UNAVAILABLE", "DEADLINE_EXCEEDED", "INTERNAL"}


def _chain(e: BaseException):
    seen: set[int] = set()
    while e is not None and id(e) not in seen and len(seen) < 6:
        seen.add(id(e))
        yield e
        e = e.__cause__ or e.__context__


def github_message(e: GitHubError) -> str:
    """NotFound and AuthError both mean 'GitHub will not show us this pull request' (GitHub answers 404 for a private
    repository without access), so the user is told to check the link and the App installation."""
    if isinstance(e, (NotFound, AuthError)):
        return MSG_PR_NOT_FOUND
    return MSG_GITHUB_DOWN


def _is_model_busy(x: BaseException) -> bool:
    if type(x).__module__.split(".")[0] == "google":                           # google.genai.errors.APIError and subclasses
        code, status = getattr(x, "code", None), getattr(x, "status", None)
        return code in _MODEL_BUSY_CODES or status in _MODEL_BUSY_STATUS
    return type(x).__name__ in ("ReadTimeout", "ConnectTimeout", "TimeoutException", "ConnectError")   # httpx, from the model call


def user_message(e: BaseException) -> str:
    """The text stored as the run's error and shown in the interface."""
    if type(e).__name__ in ("SoftTimeLimitExceeded", "TimeoutError"):
        return MSG_TIMEOUT
    for x in _chain(e):
        if isinstance(x, GitHubError):
            return github_message(x)
        if _is_model_busy(x):
            return MSG_MODEL_BUSY
    if type(e) in (ValueError, ToolError):                                      # our own validation text; subclasses (pydantic) are not echoed
        return str(e)[:300]
    return MSG_INTERNAL
