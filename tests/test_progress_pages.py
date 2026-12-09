"""Tests for the progress page: starting a path, finishing steps and path changes."""

import re

import pytest
from fastapi.testclient import TestClient

from learnpath.config import Settings
from learnpath.main import create_app
from tests.conftest import VALID_PROFILE
from tests.test_gap_pages import visible_text
from tests.test_profile_skills import skill_levels

JAVASCRIPT_ID = 7
NODE_ID = 33
PYTHON_ID = 75
SQL_ID = 92


def section(page: str, element_id: str) -> str:
    """Return the visible text of the element with the given id, or "" when absent."""
    match = re.search(rf'<(\w+)[^>]*id="{element_id}".*?</\1>', page, flags=re.DOTALL)
    return visible_text(match[0]) if match else ""


def next_step(page: str) -> str:
    """Return the name of the "up next" step, or "" when there is none."""
    match = re.search(r'id="next-step".*?<h3>(.*?)</h3>', page, flags=re.DOTALL)
    return match[1] if match else ""


def names(page: str, element_id: str) -> list[str]:
    """Return the skill names listed in a timeline or table, in page order."""
    match = re.search(rf'id="{element_id}"(.*?)</(?:ol|table)>', page, flags=re.DOTALL)
    if match is None:
        return []
    cells = re.findall(r"<h3>(.*?)</h3>|<td>(.*?)</td>\s*<td>", match[1], flags=re.DOTALL)
    return [visible_text(heading or cell).removeprefix("✓ ") for heading, cell in cells]


@pytest.fixture
def started_url(client: TestClient, profile_url: str) -> str:
    """The progress URL of a profile tracking the path JavaScript, Node.js, Python.

    At 6 hours per week: JavaScript is a new area (30 hours); Node.js and Python are
    then close (10 hours each), so the path takes 50 hours, or 9 weeks.
    """
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": NODE_ID})
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})
    client.post(f"{profile_url}/progress/plan")
    return f"{profile_url}/progress"


def test_profile_pages_link_to_progress(client: TestClient, profile_url: str) -> None:
    assert f'href="{profile_url}/progress"' in client.get(profile_url).text


def test_progress_without_a_path_points_to_gap_analysis(
    client: TestClient, profile_url: str
) -> None:
    response = client.get(f"{profile_url}/progress")

    assert response.status_code == 200
    assert "Nothing to track yet." in response.text


def test_progress_offers_to_start_the_path(client: TestClient, profile_url: str) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": NODE_ID})

    page = client.get(f"{profile_url}/progress").text

    assert "Start this path" in page
    assert next_step(page) == ""


def test_started_path_shows_what_comes_next(client: TestClient, started_url: str) -> None:
    page = client.get(started_url).text

    assert section(page, "progress-summary") == "0 of 3 steps done · about 9 weeks left"
    assert next_step(page) == "JavaScript"
    assert names(page, "upcoming-steps") == ["Node.js", "Python"]
    assert section(page, "path-changes") == ""


def test_finishing_a_step_moves_on_to_the_next(client: TestClient, started_url: str) -> None:
    response = client.post(f"{started_url}/{JAVASCRIPT_ID}/complete", data={"level": 3})

    assert response.status_code == 200
    assert section(response.text, "progress-summary") == "1 of 3 steps done · about 4 weeks left"
    assert names(response.text, "done-steps") == ["JavaScript"]
    assert next_step(response.text) == "Node.js"
    assert names(response.text, "upcoming-steps") == ["Python"]


def test_finishing_a_step_adds_the_skill_to_the_profile(
    client: TestClient, profile_url: str, started_url: str
) -> None:
    client.post(f"{started_url}/{JAVASCRIPT_ID}/complete", data={"level": 3})

    assert skill_levels(client.get(profile_url).text) == {"JavaScript": 3}


def test_finishing_every_step_finishes_the_path(client: TestClient, started_url: str) -> None:
    for skill_id in (JAVASCRIPT_ID, NODE_ID, PYTHON_ID):
        response = client.post(f"{started_url}/{skill_id}/complete", data={"level": 2})

    assert "You finished all 3 steps." in section(response.text, "progress-summary")
    assert next_step(response.text) == ""
    assert names(response.text, "done-steps") == ["JavaScript", "Node.js", "Python"]


def test_reopening_a_step_puts_it_back_on_the_path(
    client: TestClient, profile_url: str, started_url: str
) -> None:
    client.post(f"{started_url}/{JAVASCRIPT_ID}/complete", data={"level": 3})

    response = client.post(f"{started_url}/{JAVASCRIPT_ID}/reopen")

    assert next_step(response.text) == "JavaScript"
    assert names(response.text, "done-steps") == []
    assert section(response.text, "path-changes") == ""
    assert skill_levels(client.get(profile_url).text) == {}


def test_new_goal_skill_shows_as_a_path_change(
    client: TestClient, profile_url: str, started_url: str
) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": SQL_ID})

    page = client.get(started_url).text

    changes = section(page, "path-changes")
    assert "SQL was added as step 4 of the remaining steps." in changes
    assert "your next step is JavaScript" in changes
    assert names(page, "upcoming-steps") == ["Node.js", "Python", "SQL New"]
    assert section(page, "progress-summary") == "0 of 4 steps done · about 14 weeks left"


def test_removed_goal_skill_shows_as_a_path_change(
    client: TestClient, profile_url: str, started_url: str
) -> None:
    client.post(f"{profile_url}/goal-skills/{PYTHON_ID}/delete")

    page = client.get(started_url).text

    assert "Python is no longer needed" in section(page, "path-changes")
    assert names(page, "upcoming-steps") == ["Node.js"]


def test_skill_added_to_the_profile_by_hand_drops_its_step(
    client: TestClient, profile_url: str, started_url: str
) -> None:
    client.post(f"{profile_url}/skills", data={"skill_id": JAVASCRIPT_ID, "level": 4})

    page = client.get(started_url).text

    assert "JavaScript is no longer needed" in section(page, "path-changes")
    assert next_step(page) == "Node.js"


def test_accepting_the_new_plan_clears_the_change_notice(
    client: TestClient, profile_url: str, started_url: str
) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": SQL_ID})
    client.post(f"{profile_url}/goal-skills/{PYTHON_ID}/delete")

    response = client.post(f"{started_url}/plan")

    assert response.status_code == 200
    assert section(response.text, "path-changes") == ""
    assert names(response.text, "upcoming-steps") == ["Node.js", "SQL"]


def test_done_steps_survive_a_path_change(
    client: TestClient, profile_url: str, started_url: str
) -> None:
    client.post(f"{started_url}/{JAVASCRIPT_ID}/complete", data={"level": 3})
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": SQL_ID})

    page = client.post(f"{started_url}/plan").text

    assert names(page, "done-steps") == ["JavaScript"]
    assert section(page, "progress-summary") == "1 of 4 steps done · about 9 weeks left"


def test_progress_errors(client: TestClient, started_url: str) -> None:
    assert client.get("/profiles/999/progress").status_code == 404
    assert client.post("/profiles/999/progress/plan").status_code == 404
    assert client.post(f"{started_url}/{SQL_ID}/complete", data={"level": 3}).status_code == 404
    assert (
        client.post(f"{started_url}/{JAVASCRIPT_ID}/complete", data={"level": 9}).status_code == 422
    )
    assert client.post(f"{started_url}/{JAVASCRIPT_ID}/reopen").status_code == 404


def test_progress_survives_a_restart(settings: Settings) -> None:
    with TestClient(create_app(settings)) as first_run:
        profile_url = first_run.post(
            "/profiles", data=VALID_PROFILE, follow_redirects=False
        ).headers["location"]
        first_run.post(f"{profile_url}/goal-skills", data={"skill_ids": NODE_ID})
        first_run.post(f"{profile_url}/progress/plan")
        first_run.post(f"{profile_url}/progress/{JAVASCRIPT_ID}/complete", data={"level": 3})

    with TestClient(create_app(settings)) as second_run:
        page = second_run.get(f"{profile_url}/progress").text

    assert names(page, "done-steps") == ["JavaScript"]
    assert next_step(page) == "Node.js"
