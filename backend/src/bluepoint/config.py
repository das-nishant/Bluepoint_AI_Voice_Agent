"""Application configuration loaded from environment variables."""

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


# Points to repository root regardless of whether invoked from root or backend/
BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """Typed runtime configuration for Bluepoint AI."""

    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_host: str = "127.0.0.1"
    app_port: int = 8000

    database_url: str = f"sqlite:///{(BASE_DIR / 'bluepoint.db').as_posix()}"

    voice_provider: Literal["local_sim", "callkaro"] = "local_sim"

    callkaro_api_key: str = ""
    callkaro_base_url: str = "https://api.callkaro.ai"
    callkaro_agent_id: str = ""
    callkaro_webhook_secret: str = ""

    bluepoint_api_key: str = ""

    property_freshness_max_days: int = 30
    enforce_calling_hours: bool = False
    calling_hour_start: int = 9
    calling_hour_end: int = 20
    calling_timezone: str = "Asia/Kolkata"

    # Optional OpenAI-compatible LLM enhancement (deterministic runtime used when blank)
    llm_api_key: str = ""
    llm_base_url: str = "https://api.openai.com/v1"
    llm_model: str = "gpt-4o-mini"

    default_agent_version: str = "v1.2"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached runtime settings."""
    return Settings()
