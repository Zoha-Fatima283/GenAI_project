from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    llm_provider: str = "gemini"
    llm_model: str = "gemini-2.5-flash"   # model name is configuration, not code
    gemini_api_key: str = ""
    database_url: str = "postgresql+psycopg://secure:secure@localhost:5432/securespec"
    redis_url: str = "redis://localhost:6379/0"
    github_token: str = ""
    target_asvs_level: int = 1
    max_mandatory: int = 12
    max_tool_calls: int = 8

settings = Settings()
