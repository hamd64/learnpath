"""Shared pytest fixtures."""

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from learnpath.config import Settings
from learnpath.main import create_app


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings that point at a throwaway database file."""
    return Settings(database_url=f"sqlite:///{tmp_path / 'test.db'}")


@pytest.fixture
def app(settings: Settings) -> FastAPI:
    """An application backed by the throwaway database."""
    return create_app(settings)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A test client; entering it runs the app's startup and shutdown."""
    with TestClient(app) as client:
        yield client


@pytest.fixture
def profile_url(client: TestClient) -> str:
    """The page URL of a freshly created profile."""
    response = client.post("/profiles", data=VALID_PROFILE, follow_redirects=False)
    return response.headers["location"]


VALID_PROFILE = {
    "name": "Ada",
    "years_experience": "3",
    "hours_per_week": "6",
    "goal_type": "role",
    "goal_description": "Become a backend engineer",
}
