"""Tests for creating and viewing profiles."""

import pytest
from fastapi.testclient import TestClient

from learnpath.config import Settings
from learnpath.main import create_app
from learnpath.models import GoalType
from learnpath.templating import GOAL_EXAMPLES
from tests.conftest import VALID_PROFILE


def test_index_returns_ok(client: TestClient) -> None:
    response = client.get("/")

    assert response.status_code == 200
    assert "No profiles yet." in response.text


def test_pages_link_to_a_stylesheet_that_is_served(client: TestClient) -> None:
    page = client.get("/").text
    stylesheet = client.get("/static/style.css")

    assert 'rel="stylesheet" href="http://testserver/static/style.css"' in page
    assert stylesheet.status_code == 200
    assert stylesheet.headers["content-type"].startswith("text/css")


def test_new_profile_form_offers_every_goal_type(client: TestClient) -> None:
    response = client.get("/profiles/new")

    assert response.status_code == 200
    for goal_type in ("role", "project", "stack"):
        assert f'value="{goal_type}"' in response.text


def test_new_profile_form_has_an_example_for_every_goal_type(client: TestClient) -> None:
    page = client.get("/profiles/new").text

    for goal_type in GoalType:
        assert f'data-goal-type="{goal_type.value}"' in page
        assert GOAL_EXAMPLES[goal_type] in page


def test_create_profile_redirects_to_its_page(client: TestClient) -> None:
    response = client.post("/profiles", data=VALID_PROFILE, follow_redirects=False)

    assert response.status_code == 303
    page = client.get(response.headers["location"])
    assert page.status_code == 200
    assert "Ada" in page.text
    assert "Become a backend engineer" in page.text


def test_created_profile_is_listed_on_index(client: TestClient, profile_url: str) -> None:
    response = client.get("/")

    assert f'href="{profile_url}"' in response.text


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("name", "   "),
        ("years_experience", "-1"),
        ("years_experience", "lots"),
        ("hours_per_week", "0"),
        ("hours_per_week", "169"),
        ("goal_type", "hobby"),
        ("goal_description", ""),
    ],
)
def test_create_profile_rejects_invalid_input(client: TestClient, field: str, value: str) -> None:
    response = client.post("/profiles", data=VALID_PROFILE | {field: value})

    assert response.status_code == 422
    assert field in response.text
    assert "Ada" not in client.get("/").text


def test_profile_text_is_html_escaped(client: TestClient) -> None:
    response = client.post("/profiles", data=VALID_PROFILE | {"name": "<script>alert(1)</script>"})

    assert "<script>" not in response.text
    assert "&lt;script&gt;" in response.text


def test_missing_profile_returns_not_found(client: TestClient) -> None:
    response = client.get("/profiles/999")

    assert response.status_code == 404


def test_data_survives_a_restart(settings: Settings) -> None:
    with TestClient(create_app(settings)) as first_run:
        profile_url = first_run.post(
            "/profiles", data=VALID_PROFILE, follow_redirects=False
        ).headers["location"]
        first_run.post(f"{profile_url}/skills", data={"skill_id": "75", "level": "4"})

    with TestClient(create_app(settings)) as second_run:
        page = second_run.get(profile_url)

    assert page.status_code == 200
    assert "Ada" in page.text
    assert "Python" in page.text
