"""Settings that only the service needs. Infrastructure settings (DATABASE_URL, REDIS_URL, GITHUB_TOKEN)
stay in securespec.config so the shared file is not touched; all names here are prefixed or specific."""
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    environment: str = "development"                 # "production" refuses to start without the keys it needs
    service_api_key: SecretStr = SecretStr("")       # empty = no authentication (laptop development only)
    max_body_bytes: int = 2_000_000                  # largest request body accepted by the API (webhook payloads included)
    rate_limit_per_minute: int = 20                  # run creations + webhook calls per client per minute; 0 = off
    trust_proxy_headers: bool = False                # true only behind our own reverse proxy: use X-Forwarded-For as the client
    daily_cost_cap_usd: float = 10.0                 # all runs together; when reached, new verifications are refused (429)
    run_timeout_s: float = 600                       # verification of one run
    derive_timeout_s: float = 180                    # requirement derivation of one run
    auto_create_tables: bool = True                  # dev/laptop; production sets false and runs `alembic upgrade head`
    github_allowed_repos: str = ""                    # comma-separated owner/repo allowed to trigger webhook runs; empty = none
    public_url: str = ""                              # base URL of the interface, used in review links
    semgrep_enabled: bool = True                     # one Semgrep run per verification run; failure degrades to 'not run'
    semgrep_timeout_s: float = 60
    run_cost_cap_usd: float = 1.0                    # per run; when reached, remaining requirements become Insufficient Evidence
    price_in_per_m: float = 0.30                     # USD per million input tokens (checked 2026-12-01, gemini-3.5-flash-lite, paid tier)
    price_out_per_m: float = 2.50                    # USD per million output tokens (same source)
    verify_workers: int = 3                          # Table 14: requirements verified in batches of up to 3
    verifier: str = "securespec.verify:verify_requirement"   # "module:function", ZF's engine

    # X1 email alerts for High and Critical violations (off unless both ALERT_EMAIL_TO and SMTP_HOST are set)
    alert_email_to: str = ""                         # comma-separated recipients
    alert_email_from: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_user: str = ""
    smtp_password: SecretStr = SecretStr("")
    smtp_starttls: bool = True

    # GitHub App (used when registered; until then the GITHUB_TOKEN PAT from securespec.config is used)
    github_app_id: str = ""
    github_private_key_path: str = ""
    github_installation_id: str = ""                 # the one installation of the App this service acts for (digits); empty = use the PAT
    github_webhook_secret: SecretStr = SecretStr("")
