"""Tests for logging study time against a step on the progress page."""

import re

import pytest
from fastapi.testclient import TestClient

from learnpath.config import Settings
from learnpath.llm import Advisor
from learnpath.main import create_app
from tests.conftest import VALID_PROFILE
from tests.test_progress_pages import names, next_step, section

JAVASCRIPT_ID = 7
NODE_ID = 33
PYTHON_ID = 75


@pytest.fixture
def progress_url(client: TestClient, profile_url: str) -> str:
    """The progress URL of a profile tracking JavaScript (30 hours), then Node.js (10 hours).

    The profile studies 6 hours per week, so the path takes 40 hours, or 7 weeks.
    """
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": NODE_ID})
    client.post(f"{profile_url}/progress/plan")
    return f"{profile_url}/progress"


def session_ids(page: str) -> list[int]:
    """Return the ids of the study sessions listed on the page, newest first."""
    return [int(i) for i in re.findall(r"/progress/sessions/(\d+)/delete", page)]


def test_step_starts_with_no_time_logged(client: TestClient, progress_url: str) -> None:
    page = client.get(progress_url).text

    assert section(page, "step-progress") == "No time logged yet of 30 hours 0%"
    assert session_ids(page) == []
    assert "about 7 weeks left" in section(page, "progress-summary")


def test_logged_time_shows_on_the_step(client: TestClient, progress_url: str) -> None:
    response = client.post(f"{progress_url}/{JAVASCRIPT_ID}/sessions", data={"minutes": 20})

    assert response.status_code == 200
    assert section(response.text, "step-progress") == (
        "20 min logged of 30 hours · 29 h 40 min to go 1%"
    )
    assert len(session_ids(response.text)) == 1
    assert next_step(response.text) == "JavaScript"


def test_sessions_add_up_and_shorten_the_weeks_left(client: TestClient, progress_url: str) -> None:
    for minutes in (90, 600, 210):
        response = client.post(
            f"{progress_url}/{JAVASCRIPT_ID}/sessions", data={"minutes": minutes}
        )

    # 15 of 30 hours logged, so 15 + 10 hours are left: 5 weeks at 6 hours per week.
    assert section(response.text, "step-progress") == "15 h logged of 30 hours · 15 h to go 50%"
    assert "about 5 weeks left" in section(response.text, "progress-summary")
    assert len(session_ids(response.text)) == 3


def test_reaching_the_estimate_does_not_finish_the_step(
    client: TestClient, progress_url: str
) -> None:
    for _ in range(4):
        response = client.post(f"{progress_url}/{JAVASCRIPT_ID}/sessions", data={"minutes": 600})

    assert "estimate reached" in section(response.text, "step-progress")
    assert next_step(response.text) == "JavaScript"
    assert names(response.text, "done-steps") == []


def test_removing_a_session_takes_its_time_off(client: TestClient, progress_url: str) -> None:
    client.post(f"{progress_url}/{JAVASCRIPT_ID}/sessions", data={"minutes": 60})
    page = client.post(f"{progress_url}/{JAVASCRIPT_ID}/sessions", data={"minutes": 20}).text
    newest, _oldest = session_ids(page)

    response = client.post(f"{progress_url}/sessions/{newest}/delete")

    assert response.status_code == 200
    assert section(response.text, "step-progress").startswith("1 h logged of 30 hours")
    assert len(session_ids(response.text)) == 1


def test_time_logged_on_a_later_step_shows_in_the_timeline(
    client: TestClient, progress_url: str
) -> None:
    response = client.post(f"{progress_url}/{NODE_ID}/sessions", data={"minutes": 45})

    upcoming = section(response.text, "upcoming-steps")
    assert "45 min logged" in upcoming
    assert section(response.text, "step-progress") == "No time logged yet of 30 hours 0%"


def test_logged_time_is_kept_when_a_step_is_reopened(client: TestClient, progress_url: str) -> None:
    client.post(f"{progress_url}/{JAVASCRIPT_ID}/sessions", data={"minutes": 120})
    client.post(f"{progress_url}/{JAVASCRIPT_ID}/complete")

    response = client.post(f"{progress_url}/{JAVASCRIPT_ID}/reopen")

    assert section(response.text, "step-progress").startswith("2 h logged of 30 hours")


@pytest.mark.parametrize("minutes", ["0", "4", "601", "-20", "soon", ""])
def test_invalid_minutes_are_rejected(client: TestClient, progress_url: str, minutes: str) -> None:
    response = client.post(f"{progress_url}/{JAVASCRIPT_ID}/sessions", data={"minutes": minutes})

    assert response.status_code == 422
    assert session_ids(client.get(progress_url).text) == []


def test_study_time_errors(client: TestClient, profile_url: str, progress_url: str) -> None:
    log = {"minutes": 20}
    assert (
        client.post(f"/profiles/999/progress/{JAVASCRIPT_ID}/sessions", data=log).status_code == 404
    )
    assert client.post(f"{progress_url}/{PYTHON_ID}/sessions", data=log).status_code == 404
    assert client.post(f"{progress_url}/sessions/999/delete").status_code == 404

    # A session belongs to one profile and cannot be removed through another.
    page = client.post(f"{progress_url}/{JAVASCRIPT_ID}/sessions", data=log).text
    (session_id,) = session_ids(page)
    other_url = client.post("/profiles", data=VALID_PROFILE, follow_redirects=False).headers[
        "location"
    ]
    assert client.post(f"{other_url}/progress/sessions/{session_id}/delete").status_code == 404
    assert session_ids(client.get(progress_url).text) == [session_id]


def test_logged_time_survives_a_restart(settings: Settings, advisor: Advisor) -> None:
    with TestClient(create_app(settings, advisor)) as first_run:
        profile_url = first_run.post(
            "/profiles", data=VALID_PROFILE, follow_redirects=False
        ).headers["location"]
        first_run.post(f"{profile_url}/goal-skills", data={"skill_ids": NODE_ID})
        first_run.post(f"{profile_url}/progress/plan")
        first_run.post(f"{profile_url}/progress/{JAVASCRIPT_ID}/sessions", data={"minutes": 45})

    with TestClient(create_app(settings, advisor)) as second_run:
        page = second_run.get(f"{profile_url}/progress").text

    assert section(page, "step-progress").startswith("45 min logged of 30 hours")
