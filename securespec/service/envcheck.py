"""Check the configuration before starting the stack. Reports WHICH settings are missing or look wrong, never their values,
so the output is safe to paste into an issue. Pure function over settings objects; the CLI is scripts/check_env.py."""
import re
from dataclasses import dataclass

OK, WARN, FAIL = "OK", "WARN", "FAIL"
_PLACEHOLDER = re.compile(r"(your[-_ ]|change[-_ ]?me|xxxx|example|placeholder|<.*>|todo)", re.I)


@dataclass(frozen=True)
class Check:
    status: str
    name: str
    note: str


def _looks_placeholder(value: str) -> bool:
    return bool(_PLACEHOLDER.search(value))


def inspect_env(*, environment: str, gemini_key: str, service_key: str, webhook_secret: str, allowed_repos: str,
                database_url: str, semgrep_binary: str | None, daily_cap: float, run_cap: float) -> list[Check]:
    prod = environment == "production"
    bad = FAIL if prod else WARN
    out: list[Check] = []

    if not gemini_key:
        out.append(Check(FAIL, "GEMINI_API_KEY", "not set: no requirement can be derived or verified"))
    elif gemini_key.startswith("AIza") and len(gemini_key) >= 35:
        out.append(Check(OK, "GEMINI_API_KEY", "set"))            # real-key shape wins: a random key may contain "todo" by chance
    elif _looks_placeholder(gemini_key):
        out.append(Check(FAIL, "GEMINI_API_KEY", "still a placeholder"))
    else:
        out.append(Check(WARN, "GEMINI_API_KEY", "set, but not in the usual Google AI Studio shape; run scripts.check_gemini"))

    if not service_key:
        out.append(Check(bad, "SERVICE_API_KEY", "empty: the API has no authentication"))
    elif _looks_placeholder(service_key) or len(service_key) < 16:
        out.append(Check(bad, "SERVICE_API_KEY", "placeholder or shorter than 16 characters"))
    else:
        out.append(Check(OK, "SERVICE_API_KEY", "set"))

    if webhook_secret:
        out.append(Check(OK if allowed_repos.strip() else WARN, "GITHUB_WEBHOOK_SECRET",
                         "set" if allowed_repos.strip() else "set, but GITHUB_ALLOWED_REPOS is empty so every delivery is ignored"))
    else:
        out.append(Check(OK, "GITHUB_WEBHOOK_SECRET", "not set: the webhook is closed (fine unless you want PR automation)"))

    if semgrep_binary:
        out.append(Check(OK, "SEMGREP_BIN", "found"))
    else:
        out.append(Check(WARN, "SEMGREP_BIN", "not found: static analysis will not run, so no requirement can be reported Satisfied"))

    if prod and database_url.startswith("sqlite"):
        out.append(Check(FAIL, "DATABASE_URL", "SQLite is for tests; use PostgreSQL in production"))
    else:
        out.append(Check(OK, "DATABASE_URL", database_url.split(":", 1)[0]))

    if daily_cap <= 0 or run_cap <= 0:
        out.append(Check(WARN, "COST_CAPS", "a cost cap is zero or negative, so verification may be blocked or unbounded"))
    else:
        out.append(Check(OK, "COST_CAPS", "set"))
    return out


def exit_code(checks: list[Check]) -> int:
    return 1 if any(c.status == FAIL for c in checks) else 0
