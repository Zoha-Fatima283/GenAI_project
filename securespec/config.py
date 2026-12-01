
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM configuration
    
    llm_provider: str = "gemini"
    llm_model: str = "gemini-3.5-flash-lite"          # derivation stages (capabilities, applicability judge)
    verify_model: str = "gemini-3.6-flash"            # verification agent
    verifier_model: str = "gemini-3.6-flash"          # independent verifier pass
    # Optional at import time so the UI container and offline tests need no key; llm.py fails loudly at call time.
    gemini_api_key: SecretStr = SecretStr("")

    # LLM reliability
    llm_timeout_s: int = 90
    llm_max_attempts: int = 4

    # Infrastructure
    database_url: str = "postgresql+psycopg://secure:secure@localhost:5432/securespec"
    redis_url: str = "redis://localhost:6379/0"

    # GitHub integration
    github_token: SecretStr = SecretStr("")
    github_app_id: str = ""
    github_private_key_path: str = ""
    github_webhook_secret: SecretStr = SecretStr("")

    # Verification decision logic. True = decision v2 (inert-evidence check). False = decision v1, the logic of the measured S run 1
    # (use it to finish or compare runs with v1; the decision flag in every result row says which logic produced it).
    inert_evidence_check: bool = True

    # Security requirements
    target_asvs_level: int = 1
    max_mandatory: int = 12
    max_tool_calls: int = 8


settings = Settings()
