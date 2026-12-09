"""Tests for adding, changing and removing a profile's skills."""

import re

import pytest
from fastapi.testclient import TestClient

PYTHON_ID = 75
SQL_ID = 92


def skill_levels(page: str) -> dict[str, int]:
    """Read the skills table of a profile page into `{skill name: level}`."""
    rows = re.findall(r"<tr>\s*<td>(.*?)</td>(.*?)</tr>", page, flags=re.DOTALL)
    return {name: int(re.search(r'value="(\d)" selected', row)[1]) for name, row in rows}


def test_new_profile_has_no_skills(client: TestClient, profile_url: str) -> None:
    page = client.get(profile_url).text

    assert skill_levels(page) == {}
    assert "No skills yet." in page


def test_add_skill(client: TestClient, profile_url: str) -> None:
    response = client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 3})

    assert response.status_code == 200
    assert skill_levels(response.text) == {"Python": 3}


def test_added_skill_is_no_longer_offered(client: TestClient, profile_url: str) -> None:
    option = f'<option value="{PYTHON_ID}">Python</option>'
    assert option in client.get(profile_url).text

    response = client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 3})

    assert option not in response.text


def test_adding_a_skill_twice_keeps_one_entry(client: TestClient, profile_url: str) -> None:
    client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 2})

    response = client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 5})

    assert skill_levels(response.text) == {"Python": 5}


def test_change_skill_level(client: TestClient, profile_url: str) -> None:
    client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 2})
    client.post(f"{profile_url}/skills", data={"skill_id": SQL_ID, "level": 1})

    response = client.post(f"{profile_url}/skills/{PYTHON_ID}", data={"level": 4})

    assert response.status_code == 200
    assert skill_levels(response.text) == {"Python": 4, "SQL": 1}


def test_remove_skill(client: TestClient, profile_url: str) -> None:
    client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 2})
    client.post(f"{profile_url}/skills", data={"skill_id": SQL_ID, "level": 1})

    response = client.post(f"{profile_url}/skills/{PYTHON_ID}/delete")

    assert response.status_code == 200
    assert skill_levels(response.text) == {"SQL": 1}


@pytest.mark.parametrize("level", ["0", "6", "high", ""])
def test_add_skill_rejects_invalid_level(client: TestClient, profile_url: str, level: str) -> None:
    response = client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": level})

    assert response.status_code == 422
    assert skill_levels(client.get(profile_url).text) == {}


@pytest.mark.parametrize("level", ["0", "6"])
def test_change_level_rejects_invalid_level(
    client: TestClient, profile_url: str, level: str
) -> None:
    client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 2})

    response = client.post(f"{profile_url}/skills/{PYTHON_ID}", data={"level": level})

    assert response.status_code == 422
    assert skill_levels(client.get(profile_url).text) == {"Python": 2}


def test_add_skill_outside_the_catalogue_returns_not_found(
    client: TestClient, profile_url: str
) -> None:
    response = client.post(f"{profile_url}/skills", data={"skill_id": 999_999, "level": 3})

    assert response.status_code == 404


def test_add_skill_to_missing_profile_returns_not_found(client: TestClient) -> None:
    response = client.post("/profiles/999/skills", data={"skill_id": PYTHON_ID, "level": 3})

    assert response.status_code == 404


def test_change_or_remove_skill_not_on_profile_returns_not_found(
    client: TestClient, profile_url: str
) -> None:
    assert client.post(f"{profile_url}/skills/{PYTHON_ID}", data={"level": 3}).status_code == 404
    assert client.post(f"{profile_url}/skills/{PYTHON_ID}/delete").status_code == 404
