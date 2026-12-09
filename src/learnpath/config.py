"""Application settings, loaded from the environment and an optional `.env` file."""

from functools import lru_cache
from pathlib import Path

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Runtime configuration; override any field with a `LEARNPATH_`-prefixed variable."""

    model_config = SettingsConfigDict(env_prefix="LEARNPATH_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///learnpath.db"
    data_dir: Path = PACKAGE_DIR / "data"

    llm_model: str = "claude-opus-5-5"
    llm_timeout_seconds: float = 30.0
    # Read from the unprefixed ANTHROPIC_API_KEY, the name the Anthropic SDK itself uses.
    anthropic_api_key: SecretStr | None = Field(default=None, validation_alias="ANTHROPIC_API_KEY")


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
