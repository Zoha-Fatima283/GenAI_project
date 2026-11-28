"""Settings that only the service needs. Infrastructure settings (DATABASE_URL, REDIS_URL, GITHUB_TOKEN)
stay in securespec.config so the shared file is not touched; all names here are prefixed or specific."""
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class ServiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    service_api_key: SecretStr = SecretStr("")       # empty = no authentication (laptop development only)
    run_timeout_s: float = 600                       # verification of one run
    derive_timeout_s: float = 180                    # requirement derivation of one run
    verify_workers: int = 3                          # Table 14: requirements verified in batches of up to 3
    verifier: str = "securespec.verify:verify_requirement"   # "module:function", ZF's engine

    # GitHub App (used when registered; until then the GITHUB_TOKEN PAT from securespec.config is used)
    github_app_id: str = ""
    github_private_key_path: str = ""
    github_webhook_secret: SecretStr = SecretStr("")
