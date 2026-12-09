"""Tests for the learning path page."""

import re

from fastapi.testclient import TestClient

from tests.test_gap_pages import skill_id_by_name, visible_text

JAVASCRIPT_ID = 7
PYTHON_ID = 75


def path_steps(page: str) -> list[tuple[str, str]]:
    """Read the timeline into `[(skill name, when)]`."""
    steps = re.findall(r'<h3>(.*?)</h3>.*?<p class="when">(.*?)</p>', page, flags=re.DOTALL)
    return [(visible_text(name), visible_text(when)) for name, when in steps]


def test_profile_pages_link_to_the_learning_path(client: TestClient, profile_url: str) -> None:
    assert f'href="{profile_url}/path"' in client.get(profile_url).text


def test_path_without_goal_skills_points_to_gap_analysis(
    client: TestClient, profile_url: str
) -> None:
    response = client.get(f"{profile_url}/path")

    assert response.status_code == 200
    assert "No path yet." in response.text
    assert path_steps(response.text) == []


def test_path_orders_missing_skills_and_schedules_them(
    client: TestClient, profile_url: str
) -> None:
    next_js_id = skill_id_by_name(client.get(f"{profile_url}/gap").text, "Next.js")
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": next_js_id})
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})

    page = client.get(f"{profile_url}/path").text

    # The profile knows nothing and studies 6 hours per week. JavaScript is a new area
    # (30 hours); the rest are close to an earlier step (10 hours each), Python through
    # the stack tiers table.
    assert path_steps(page) == [
        ("JavaScript", "Weeks 1 to 5"),
        ("Node.js", "Weeks 6 to 7"),
        ("Next.js", "Weeks 7 to 9"),
        ("Python", "Weeks 9 to 10"),
    ]
    assert "Builds on Node.js" in page
    assert "New area for you" in page
    summary = visible_text(re.search(r'<dl class="stats".*?</dl>', page, flags=re.DOTALL)[0])
    assert summary == "steps 4 hours of study 60 weeks at 6 hours per week 10"


def test_path_skips_skills_the_profile_already_has(client: TestClient, profile_url: str) -> None:
    next_js_id = skill_id_by_name(client.get(f"{profile_url}/gap").text, "Next.js")
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": next_js_id})

    client.post(f"{profile_url}/skills", data={"skill_id": JAVASCRIPT_ID, "level": 3})

    assert path_steps(client.get(f"{profile_url}/path").text) == [
        ("Node.js", "Weeks 1 to 2"),
        ("Next.js", "Weeks 2 to 4"),
    ]


def test_path_is_empty_when_nothing_is_missing(client: TestClient, profile_url: str) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})
    client.post(f"{profile_url}/skills", data={"skill_id": PYTHON_ID, "level": 2})

    page = client.get(f"{profile_url}/path").text

    assert path_steps(page) == []
    assert "nothing left to learn" in page


def test_gap_page_offers_the_path_only_when_something_is_missing(
    client: TestClient, profile_url: str
) -> None:
    assert "Next: learning path" not in client.get(f"{profile_url}/gap").text

    response = client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})

    assert "Next: learning path" in response.text


def test_path_for_missing_profile_returns_not_found(client: TestClient) -> None:
    assert client.get("/profiles/999/path").status_code == 404
