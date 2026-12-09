"""Application settings, loaded from the environment and an optional `.env` file."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PACKAGE_DIR = Path(__file__).resolve().parent


class Settings(BaseSettings):
    """Runtime configuration; override any field with a `LEARNPATH_`-prefixed variable."""

    model_config = SettingsConfigDict(env_prefix="LEARNPATH_", env_file=".env", extra="ignore")

    database_url: str = "sqlite:///learnpath.db"
    data_dir: Path = PACKAGE_DIR / "data"


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings instance."""
    return Settings()
