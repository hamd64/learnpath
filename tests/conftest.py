"""Shared pytest fixtures."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import anthropic
import httpx2
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from learnpath.config import Settings
from learnpath.llm import Advisor
from learnpath.main import create_app

VALID_PROFILE = {"name": "Ada", "years_experience": "3", "hours_per_week": "6"}
VALID_GOAL = {"goal_type": "role", "goal_description": "Become a backend engineer"}


class FakeLLM:
    """Stands in for the Anthropic API: answers every request with what a test set up.

    It is plugged into the real SDK as its HTTP transport, so the app's own
    request building, parsing and error handling all run.
    """

    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self._respond = lambda: self._message("{}")

    def __call__(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(json.loads(request.content))
        return self._respond()

    def suggests(self, *picks: tuple[int, str], summary: str = "Focus on the backend.") -> None:
        """Answer with these `(skill id, reason)` suggestions."""
        skills = [{"skill_id": skill_id, "reason": reason} for skill_id, reason in picks]
        self.answers_json({"summary": summary, "skills": skills})

    def answers_json(self, answer: dict[str, Any]) -> None:
        """Answer with a message whose text is this JSON object."""
        self.answers_text(json.dumps(answer))

    def answers_text(self, text: str, stop_reason: str = "end_turn") -> None:
        """Answer with a message whose text is `text`."""
        self._respond = lambda: self._message(text, stop_reason)

    def fails_with_status(self, status_code: int, error_type: str) -> None:
        """Answer with an API error."""
        body = {"type": "error", "error": {"type": error_type, "message": "simulated failure"}}
        self._respond = lambda: httpx2.Response(status_code, json=body)

    def raises(self, error: Exception) -> None:
        """Fail at the network level, for example with a timeout."""

        def respond() -> httpx2.Response:
            raise error

        self._respond = respond

    @staticmethod
    def _message(text: str, stop_reason: str = "end_turn") -> httpx2.Response:
        body = {
            "id": "msg_test",
            "type": "message",
            "role": "assistant",
            "model": "claude-opus-5-5",
            "content": [{"type": "text", "text": text}],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        }
        return httpx2.Response(200, json=body)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    """Settings that point at a throwaway database file and ignore any local `.env`."""
    return Settings(_env_file=None, database_url=f"sqlite:///{tmp_path / 'test.db'}")


@pytest.fixture
def llm() -> FakeLLM:
    """The fake LLM behind the app's advisor."""
    return FakeLLM()


@pytest.fixture
def advisor(llm: FakeLLM) -> Advisor:
    """A real advisor whose SDK client talks to the fake LLM instead of the network."""
    client = anthropic.Anthropic(
        api_key="not-a-real-key",
        max_retries=0,
        http_client=anthropic.DefaultHttpxClient(transport=httpx2.MockTransport(llm)),
    )
    return Advisor(client, model="claude-opus-5-5")


@pytest.fixture
def app(settings: Settings, advisor: Advisor) -> FastAPI:
    """An application backed by the throwaway database and the fake LLM."""
    return create_app(settings, advisor)


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    """A test client; entering it runs the app's startup and shutdown."""
    with TestClient(app) as client:
        yield client


@pytest.fixture
def profile_url(client: TestClient) -> str:
    """The page URL of a freshly created profile that has its goal set."""
    url = new_profile_url(client)
    client.post(f"{url}/goal", data=VALID_GOAL)
    return url


def new_profile_url(client: TestClient) -> str:
    """Create a profile without a goal and return its page URL."""
    response = client.post("/profiles", data=VALID_PROFILE, follow_redirects=False)
    return response.headers["location"]
