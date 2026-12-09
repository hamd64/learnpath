"""Tests for the assistant on the gap page, including what happens when the LLM fails."""

import re

import httpx2
import pytest
from fastapi.testclient import TestClient

from learnpath.config import Settings
from learnpath.llm import Advisor
from learnpath.main import create_app
from tests.conftest import VALID_GOAL, VALID_PROFILE, FakeLLM
from tests.test_gap_pages import table_rows, visible_text

NODE_ID = 33
PYTHON_ID = 75
SQL_ID = 92


def suggestions(page: str) -> dict[int, str]:
    """Read the suggestion checkboxes into `{skill id: "name reason"}`."""
    items = re.findall(r'name="skill_ids" value="(\d+)" checked>(.*?)</label>', page, re.DOTALL)
    return {int(skill_id): visible_text(text) for skill_id, text in items}


def test_gap_page_offers_the_assistant(client: TestClient, profile_url: str) -> None:
    page = client.get(f"{profile_url}/gap").text

    assert "Suggest skills for my goal" in page
    assert f'action="{profile_url}/goal-suggestions"' in page


def test_suggestions_are_shown_with_reasons(
    client: TestClient, profile_url: str, llm: FakeLLM
) -> None:
    llm.suggests(
        (PYTHON_ID, "Python is the usual backend language."),
        (SQL_ID, "Backends store data in SQL databases."),
        summary="Start with a language and a database.",
    )

    response = client.post(f"{profile_url}/goal-suggestions")

    assert response.status_code == 200
    assert "Start with a language and a database." in response.text
    assert suggestions(response.text) == {
        PYTHON_ID: "Python Python is the usual backend language.",
        SQL_ID: "SQL Backends store data in SQL databases.",
    }


def test_suggesting_does_not_change_the_goal(
    client: TestClient, profile_url: str, llm: FakeLLM
) -> None:
    llm.suggests((PYTHON_ID, "Useful."))

    client.post(f"{profile_url}/goal-suggestions")

    assert table_rows(client.get(f"{profile_url}/gap").text, "missing-skills") == {}


def test_ticked_suggestions_are_added_with_their_prerequisites(
    client: TestClient, profile_url: str
) -> None:
    response = client.post(f"{profile_url}/goal-skills", data={"skill_ids": [NODE_ID, PYTHON_ID]})

    assert set(table_rows(response.text, "missing-skills")) == {"JavaScript", "Node.js", "Python"}


def test_adding_with_nothing_ticked_changes_nothing(client: TestClient, profile_url: str) -> None:
    response = client.post(f"{profile_url}/goal-skills", data={})

    assert response.status_code == 200
    assert table_rows(response.text, "missing-skills") == {}


def test_skills_outside_the_catalogue_are_dropped(
    client: TestClient, profile_url: str, llm: FakeLLM
) -> None:
    llm.suggests((999_999, "Invented by the model."), (PYTHON_ID, "Real."), (PYTHON_ID, "Again."))

    response = client.post(f"{profile_url}/goal-suggestions")

    assert suggestions(response.text) == {PYTHON_ID: "Python Again."}


def test_skills_already_in_the_goal_are_not_suggested_again(
    client: TestClient, profile_url: str, llm: FakeLLM
) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})
    llm.suggests((PYTHON_ID, "Already chosen."), (SQL_ID, "New."))

    response = client.post(f"{profile_url}/goal-suggestions")

    assert suggestions(response.text) == {SQL_ID: "SQL New."}
    sent = llm.requests[-1]["messages"][0]["content"]
    assert "Skills already chosen for the goal: Python" in sent
    assert f"{PYTHON_ID} | Python" not in sent


def test_no_usable_suggestions_says_so(client: TestClient, profile_url: str, llm: FakeLLM) -> None:
    llm.suggests(summary="Nothing in the catalogue fits this goal.")

    response = client.post(f"{profile_url}/goal-suggestions")

    assert "Nothing in the catalogue fits this goal." in response.text
    assert "The assistant had no new skills to suggest." in response.text


def test_reasons_from_the_model_are_html_escaped(
    client: TestClient, profile_url: str, llm: FakeLLM
) -> None:
    llm.suggests((PYTHON_ID, "<script>alert(1)</script>"))

    response = client.post(f"{profile_url}/goal-suggestions")

    assert "<script>" not in response.text
    assert "&lt;script&gt;" in response.text


def fail_with_timeout(llm: FakeLLM) -> None:
    llm.raises(httpx2.ReadTimeout("simulated timeout"))


def fail_with_outage(llm: FakeLLM) -> None:
    llm.raises(httpx2.ConnectError("simulated outage"))


def fail_with_bad_key(llm: FakeLLM) -> None:
    llm.fails_with_status(401, "authentication_error")


def fail_with_server_error(llm: FakeLLM) -> None:
    llm.fails_with_status(500, "api_error")


def fail_with_malformed_answer(llm: FakeLLM) -> None:
    llm.answers_text("I would learn Python first.")


@pytest.mark.parametrize(
    ("fail", "message"),
    [
        (fail_with_timeout, "The assistant took too long to answer."),
        (fail_with_outage, "The assistant could not be reached."),
        (fail_with_bad_key, "The API key was rejected."),
        (fail_with_server_error, "The assistant returned an error (500)."),
        (fail_with_malformed_answer, "not in the expected format"),
    ],
)
def test_llm_failure_keeps_the_page_working(
    client: TestClient, profile_url: str, llm: FakeLLM, fail: object, message: str
) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": SQL_ID})
    fail(llm)

    response = client.post(f"{profile_url}/goal-suggestions")

    # The page still renders, explains the failure, and keeps the goal and the manual picker.
    assert response.status_code == 200
    assert message in response.text
    assert "You can still pick goal skills by hand" in response.text
    assert suggestions(response.text) == {}
    assert set(table_rows(response.text, "missing-skills")) == {"SQL"}
    assert f'<option value="{PYTHON_ID}">Python</option>' in response.text
    assert "Ask again" in response.text


def test_manual_picking_works_after_a_failure(
    client: TestClient, profile_url: str, llm: FakeLLM
) -> None:
    fail_with_outage(llm)
    client.post(f"{profile_url}/goal-suggestions")

    response = client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})

    assert set(table_rows(response.text, "missing-skills")) == {"Python"}


def test_asking_again_after_a_failure_can_succeed(
    client: TestClient, profile_url: str, llm: FakeLLM
) -> None:
    fail_with_timeout(llm)
    client.post(f"{profile_url}/goal-suggestions")
    llm.suggests((PYTHON_ID, "Useful."))

    response = client.post(f"{profile_url}/goal-suggestions")

    assert suggestions(response.text) == {PYTHON_ID: "Python Useful."}


def test_suggestions_for_missing_profile_return_not_found(client: TestClient) -> None:
    assert client.post("/profiles/999/goal-suggestions").status_code == 404


def test_app_without_credentials_starts_and_falls_back(
    settings: Settings, monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    # No key in the settings or the environment, and no saved Anthropic login to find.
    for name in ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "ANTHROPIC_PROFILE"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("ANTHROPIC_CONFIG_DIR", str(tmp_path_factory.mktemp("no-anthropic-login")))
    monkeypatch.setenv("HOME", str(tmp_path_factory.mktemp("empty-home")))

    with TestClient(create_app(settings, Advisor.from_settings(settings))) as client:
        profile_url = client.post("/profiles", data=VALID_PROFILE, follow_redirects=False).headers[
            "location"
        ]
        client.post(f"{profile_url}/goal", data=VALID_GOAL)
        response = client.post(f"{profile_url}/goal-suggestions")

    assert response.status_code == 200
    assert "The assistant is not set up on this server." in response.text
    assert "You can still pick goal skills by hand" in response.text
