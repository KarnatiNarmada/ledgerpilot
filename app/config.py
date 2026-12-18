"""Settings read from environment variables (.env file locally, Cloud Run settings in production).

Keeping keys and URLs here, not in code, means you can switch from SQLite to
Postgres, or from Haiku to Sonnet, without editing any Python file.
"""
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    anthropic_api_key: str = ""
    database_url: str = "sqlite:///data/ledgerpilot.db"
    extract_model: str = "claude-haiku-5-5"
    agent_model: str = "claude-haiku-5-5"
    agent_max_steps: int = 8
    # Web pages allowed to call the API from a browser, comma-separated (the Next.js app)
    cors_origins: str = "http://localhost:3000"
    # Public demo safety: most invoice uploads per day (UTC) across all visitors. 0 = no limit.
    demo_daily_upload_limit: int = 0

    @field_validator("database_url")
    @classmethod
    def use_psycopg3(cls, url: str) -> str:
        # Neon gives "postgresql://..."; SQLAlchemy needs to be told to use the psycopg 3 driver.
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
