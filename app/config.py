"""Settings read from environment variables (.env file).

Keeping keys and URLs here, not in code, means you can switch from SQLite to
Postgres, or from Haiku to Sonnet, without editing any Python file.
"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str = ""
    database_url: str = "sqlite:///data/ledgerpilot.db"
    extract_model: str = "claude-haiku-5-5"
    agent_model: str = "claude-haiku-5-5"
    agent_max_steps: int = 8
    # Web pages allowed to call the API from a browser (the Next.js app)
    cors_origins: list[str] = ["http://localhost:3000"]


settings = Settings()
