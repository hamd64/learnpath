"""Tests for the assistant's hour estimates on the learning path."""

import re

import httpx2
import pytest
from fastapi.testclient import TestClient

from learnpath.config import Settings
from learnpath.llm import Advisor
from learnpath.main import create_app
from tests.conftest import VALID_PROFILE, FakeLLM
from tests.test_gap_pages import visible_text
from tests.test_path_pages import path_steps

JAVASCRIPT_ID = 7
NODE_ID = 33
PYTHON_ID = 75


def estimates(llm: FakeLLM, *hours: tuple[int, int]) -> None:
    """Make the fake LLM answer with these `(skill id, hours)` estimates."""
    answer = [{"skill_id": i, "hours": h, "reason": f"About {h} hours for you."} for i, h in hours]
    llm.answers_json({"estimates": answer})


def step_hours(page: str) -> dict[str, str]:
    """Read the timeline into `{skill name: "N hours" plus any badge}`."""
    steps = re.findall(r"<h3>(.*?)</h3>\s*<p class=\"muted\">(.*?)</p>", page, flags=re.DOTALL)
    return {visible_text(name): visible_text(details).split("· ")[-1] for name, details in steps}


@pytest.fixture
def path_url(client: TestClient, profile_url: str) -> str:
    """The path URL of a profile whose path is JavaScript (30 hours), Node.js (10 hours)."""
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": NODE_ID})
    return f"{profile_url}/path"


def test_path_starts_with_standard_hours(client: TestClient, path_url: str) -> None:
    page = client.get(path_url).text

    assert step_hours(page) == {"JavaScript": "30 hours", "Node.js": "10 hours"}
    assert "Estimate hours with AI" in page
    assert "Use standard hours" not in page


def test_estimates_replace_the_standard_hours(
    client: TestClient, path_url: str, llm: FakeLLM
) -> None:
    estimates(llm, (JAVASCRIPT_ID, 45), (NODE_ID, 18))

    response = client.post(f"{path_url}/estimates")

    assert response.status_code == 200
    assert step_hours(response.text) == {
        "JavaScript": "45 hours AI estimate",
        "Node.js": "18 hours AI estimate",
    }
    assert "About 45 hours for you." in response.text
    # 63 hours at 6 hours per week.
    assert path_steps(response.text) == [
        ("JavaScript", "Weeks 1 to 8"),
        ("Node.js", "Weeks 8 to 11"),
    ]
    assert "Estimate again" in response.text


def test_request_describes_the_learner_and_the_steps(
    client: TestClient, profile_url: str, path_url: str, llm: FakeLLM
) -> None:
    client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 4})
    estimates(llm)

    client.post(f"{path_url}/estimates")

    prompt = llm.requests[0]["messages"][0]["content"]
    assert "Skills the learner has: Python (level 4)" in prompt
    assert (
        f"{JAVASCRIPT_ID} | JavaScript | builds on: nothing in the path | default: 10 hours"
        in prompt
    )
    assert f"{NODE_ID} | Node.js | builds on: JavaScript | default: 10 hours" in prompt


def test_estimates_are_kept_within_bounds_and_to_the_path(
    client: TestClient, path_url: str, llm: FakeLLM
) -> None:
    estimates(llm, (JAVASCRIPT_ID, 5000), (NODE_ID, 0), (PYTHON_ID, 40))

    response = client.post(f"{path_url}/estimates")

    assert step_hours(response.text) == {
        "JavaScript": "120 hours AI estimate",
        "Node.js": "5 hours AI estimate",
    }


def test_steps_without_an_estimate_keep_standard_hours(
    client: TestClient, path_url: str, llm: FakeLLM
) -> None:
    estimates(llm, (JAVASCRIPT_ID, 45))

    response = client.post(f"{path_url}/estimates")

    assert step_hours(response.text) == {
        "JavaScript": "45 hours AI estimate",
        "Node.js": "10 hours",
    }


def test_progress_page_uses_the_estimates(
    client: TestClient, profile_url: str, path_url: str, llm: FakeLLM
) -> None:
    estimates(llm, (JAVASCRIPT_ID, 45), (NODE_ID, 18))
    client.post(f"{path_url}/estimates")
    client.post(f"{profile_url}/progress/plan")

    page = client.get(f"{profile_url}/progress").text

    assert "about 11 weeks left" in page


def test_standard_hours_can_be_restored(client: TestClient, path_url: str, llm: FakeLLM) -> None:
    estimates(llm, (JAVASCRIPT_ID, 45), (NODE_ID, 18))
    client.post(f"{path_url}/estimates")

    response = client.post(f"{path_url}/estimates/delete")

    assert response.status_code == 200
    assert step_hours(response.text) == {"JavaScript": "30 hours", "Node.js": "10 hours"}


@pytest.mark.parametrize("had_estimates", [False, True])
def test_llm_failure_keeps_the_hours_the_path_had(
    client: TestClient, path_url: str, llm: FakeLLM, had_estimates: bool
) -> None:
    expected = {"JavaScript": "30 hours", "Node.js": "10 hours"}
    if had_estimates:
        estimates(llm, (JAVASCRIPT_ID, 45), (NODE_ID, 18))
        client.post(f"{path_url}/estimates")
        expected = {"JavaScript": "45 hours AI estimate", "Node.js": "18 hours AI estimate"}
    llm.raises(httpx2.ConnectError("simulated outage"))

    response = client.post(f"{path_url}/estimates")

    assert response.status_code == 200
    assert "Hours were not estimated" in response.text
    assert "The assistant could not be reached." in response.text
    assert step_hours(response.text) == expected


def test_estimate_errors(client: TestClient) -> None:
    assert client.post("/profiles/999/path/estimates").status_code == 404
    assert client.post("/profiles/999/path/estimates/delete").status_code == 404


def test_estimates_survive_a_restart(settings: Settings, advisor: Advisor, llm: FakeLLM) -> None:
    estimates(llm, (JAVASCRIPT_ID, 45), (NODE_ID, 18))
    with TestClient(create_app(settings, advisor)) as first_run:
        profile_url = first_run.post(
            "/profiles", data=VALID_PROFILE, follow_redirects=False
        ).headers["location"]
        first_run.post(f"{profile_url}/goal-skills", data={"skill_ids": NODE_ID})
        first_run.post(f"{profile_url}/path/estimates")

    with TestClient(create_app(settings, advisor)) as second_run:
        page = second_run.get(f"{profile_url}/path").text

    assert step_hours(page) == {
        "JavaScript": "45 hours AI estimate",
        "Node.js": "18 hours AI estimate",
    }
