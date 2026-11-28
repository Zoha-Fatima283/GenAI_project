"""python -m scripts.check_env   -> checks .env before `docker compose up`. Prints names and statuses, never values."""
import sys

from securespec.config import settings as app
from securespec.service.envcheck import FAIL, OK, exit_code, inspect_env
from securespec.service.settings import ServiceSettings
from securespec.verify.semgrep_runner import semgrep_binary


def main() -> int:
    s = ServiceSettings()
    checks = inspect_env(
        environment=s.environment, gemini_key=app.gemini_api_key.get_secret_value(),
        service_key=s.service_api_key.get_secret_value(), webhook_secret=s.github_webhook_secret.get_secret_value(),
        allowed_repos=s.github_allowed_repos, database_url=app.database_url, semgrep_binary=semgrep_binary(),
        daily_cap=s.daily_cost_cap_usd, run_cap=s.run_cost_cap_usd)
    for c in checks:
        mark = {OK: "ok  ", FAIL: "FAIL"}.get(c.status, "warn")
        print(f"[{mark}] {c.name}: {c.note}")
    return exit_code(checks)


if __name__ == "__main__":
    sys.exit(main())
