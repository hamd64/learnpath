"""Tests for the gap analysis page and the goal skill forms."""

import re

from fastapi.testclient import TestClient

from learnpath.config import Settings
from learnpath.main import create_app
from tests.conftest import VALID_PROFILE

NODE_ID = 33
PYTHON_ID = 75
SQL_ID = 92
POSTGRESQL_ID = 14
NEXT_JS = "Next.js"


def table_rows(page: str, table_id: str) -> dict[str, tuple[str, str]]:
    """Read a gap table into `{skill name: (status, why)}`."""
    table = re.search(rf'<table id="{table_id}">(.*?)</table>', page, flags=re.DOTALL)
    if table is None:
        return {}
    rows = re.findall(
        r"<tr>\s*<td>(.*?)</td>\s*<td>(.*?)</td>\s*<td>(.*?)</td>", table[1], re.DOTALL
    )
    return {name: (visible_text(status), visible_text(why)) for name, status, why in rows}


def visible_text(html: str) -> str:
    """Drop tags and collapse whitespace, leaving the text a reader sees."""
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def skill_id_by_name(page: str, name: str) -> int:
    """Find a skill's id in the "add" dropdown of a page."""
    return int(re.search(rf'<option value="(\d+)">{re.escape(name)}</option>', page)[1])


def test_profile_page_links_to_gap_analysis(client: TestClient, profile_url: str) -> None:
    assert f'href="{profile_url}/gap"' in client.get(profile_url).text


def test_gap_starts_empty(client: TestClient, profile_url: str) -> None:
    response = client.get(f"{profile_url}/gap")

    assert response.status_code == 200
    assert "No goal skills yet." in response.text
    assert "Become a backend engineer" in response.text


def test_added_goal_skill_is_missing(client: TestClient, profile_url: str) -> None:
    response = client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})

    assert response.status_code == 200
    assert table_rows(response.text, "missing-skills") == {"Python": ("Missing", "Goal skill")}
    assert "missing 1 of the 1 skills" in response.text


def test_adding_a_goal_skill_adds_its_prerequisites(client: TestClient, profile_url: str) -> None:
    next_js_id = skill_id_by_name(client.get(f"{profile_url}/gap").text, NEXT_JS)

    response = client.post(f"{profile_url}/goal-skills", data={"skill_ids": next_js_id})

    assert table_rows(response.text, "missing-skills") == {
        "JavaScript": ("Missing", "Prerequisite of Node.js"),
        "Next.js": ("Missing", "Goal skill"),
        "Node.js": ("Missing", "Prerequisite of Next.js"),
    }


def test_skills_on_the_profile_are_not_missing(client: TestClient, profile_url: str) -> None:
    client.post(f"{profile_url}/skills", data={"skill_id": SQL_ID, "level": 4})

    response = client.post(f"{profile_url}/goal-skills", data={"skill_ids": POSTGRESQL_ID})

    assert table_rows(response.text, "missing-skills") == {"PostgreSQL": ("Missing", "Goal skill")}
    assert table_rows(response.text, "covered-skills") == {
        "SQL": ("Advanced", "Prerequisite of PostgreSQL")
    }
    assert "missing 1 of the 2 skills" in response.text


def test_gap_closes_when_the_skill_is_added_to_the_profile(
    client: TestClient, profile_url: str
) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})

    client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 2})
    page = client.get(f"{profile_url}/gap").text

    assert table_rows(page, "missing-skills") == {}
    assert "You have every skill this goal needs." in page


def test_remove_goal_skill_keeps_the_others(client: TestClient, profile_url: str) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": POSTGRESQL_ID})

    response = client.post(f"{profile_url}/goal-skills/{SQL_ID}/delete")

    assert response.status_code == 200
    assert table_rows(response.text, "missing-skills") == {"PostgreSQL": ("Missing", "Goal skill")}


def test_goal_skill_is_no_longer_offered_once_added(client: TestClient, profile_url: str) -> None:
    option = f'<option value="{PYTHON_ID}">Python</option>'
    assert option in client.get(f"{profile_url}/gap").text

    response = client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})

    assert option not in response.text


def test_adding_a_goal_skill_twice_keeps_one_entry(client: TestClient, profile_url: str) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})

    response = client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})

    assert table_rows(response.text, "missing-skills") == {"Python": ("Missing", "Goal skill")}


def test_goal_skill_errors(client: TestClient, profile_url: str) -> None:
    assert client.get("/profiles/999/gap").status_code == 404
    assert (
        client.post("/profiles/999/goal-skills", data={"skill_ids": PYTHON_ID}).status_code == 404
    )
    assert client.post(f"{profile_url}/goal-skills", data={"skill_ids": 999_999}).status_code == 404
    assert client.post(f"{profile_url}/goal-skills", data={"skill_ids": "x"}).status_code == 422
    assert client.post(f"{profile_url}/goal-skills/{PYTHON_ID}/delete").status_code == 404


def test_goal_skills_survive_a_restart(settings: Settings) -> None:
    with TestClient(create_app(settings)) as first_run:
        profile_url = first_run.post(
            "/profiles", data=VALID_PROFILE, follow_redirects=False
        ).headers["location"]
        first_run.post(f"{profile_url}/goal-skills", data={"skill_ids": NODE_ID})

    with TestClient(create_app(settings)) as second_run:
        page = second_run.get(f"{profile_url}/gap").text

    assert set(table_rows(page, "missing-skills")) == {"JavaScript", "Node.js"}
