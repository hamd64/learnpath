"""Tests for setting a profile's goal, by hand or from a job description."""

import re

import httpx2
import pytest
from fastapi.testclient import TestClient

from learnpath.models import GoalType
from learnpath.templating import GOAL_EXAMPLES
from tests.conftest import VALID_GOAL, FakeLLM, new_profile_url
from tests.test_advisor_pages import suggestions
from tests.test_gap_pages import table_rows

NODE_ID = 33
PYTHON_ID = 75
SQL_ID = 92
JOB_TEXT = "Backend Engineer at Example Corp. You will build Python services on PostgreSQL."


@pytest.fixture
def new_url(client: TestClient) -> str:
    """The page URL of a profile that has no goal yet."""
    return new_profile_url(client)


def job_reads(
    llm: FakeLLM, goal: str = "Become a backend engineer who builds Python services."
) -> None:
    """Make the fake LLM turn the job description into a goal needing Python and SQL."""
    llm.answers_json(
        {
            "goal_description": goal,
            "skills": [
                {"skill_id": PYTHON_ID, "reason": "The services are written in Python."},
                {"skill_id": SQL_ID, "reason": "The data lives in PostgreSQL."},
            ],
        }
    )


def goal_description(page: str) -> str:
    """Return the text in the goal form's description box."""
    return re.search(r'name="goal_description"[^>]*>(.*?)</textarea>', page, flags=re.DOTALL)[1]


def checked_goal_type(page: str) -> str:
    """Return the goal type ticked in the goal form."""
    return re.search(r'name="goal_type" value="(\w+)" required checked', page)[1]


def test_new_profile_has_no_goal_and_points_to_the_goal_step(
    client: TestClient, new_url: str
) -> None:
    page = client.get(new_url).text

    assert "No goal yet." in page
    assert f'href="{new_url}/goal"' in page
    assert "Next: set your goal" in page


def test_goal_form_offers_every_goal_type_with_an_example(client: TestClient, new_url: str) -> None:
    page = client.get(f"{new_url}/goal").text

    for goal_type in GoalType:
        assert f'name="goal_type" value="{goal_type.value}"' in page
        assert GOAL_EXAMPLES[goal_type] in page


def test_saving_a_goal_moves_on_to_the_gap_analysis(client: TestClient, new_url: str) -> None:
    response = client.post(f"{new_url}/goal", data=VALID_GOAL, follow_redirects=False)

    assert response.status_code == 303
    assert response.headers["location"] == f"{new_url}/gap"
    page = client.get(new_url).text
    assert "Become a backend engineer" in page
    assert "No goal yet." not in page


def test_goal_shows_on_the_profile_list(client: TestClient, new_url: str) -> None:
    assert "No goal yet." in client.get("/").text

    client.post(f"{new_url}/goal", data=VALID_GOAL)

    assert "Become a backend engineer" in client.get("/").text


def test_goal_can_be_changed(client: TestClient, profile_url: str) -> None:
    page = client.get(f"{profile_url}/goal").text
    assert goal_description(page) == "Become a backend engineer"
    assert checked_goal_type(page) == "role"

    client.post(f"{profile_url}/goal", data={"goal_type": "stack", "goal_description": "Learn Go"})

    page = client.get(f"{profile_url}/goal").text
    assert goal_description(page) == "Learn Go"
    assert checked_goal_type(page) == "stack"


def test_changing_the_goal_keeps_the_goal_skills(client: TestClient, profile_url: str) -> None:
    client.post(f"{profile_url}/goal-skills", data={"skill_ids": PYTHON_ID})

    response = client.post(
        f"{profile_url}/goal", data={"goal_type": "stack", "goal_description": "Learn Go"}
    )

    assert set(table_rows(response.text, "missing-skills")) == {"Python"}


@pytest.mark.parametrize(
    ("field", "value"),
    [("goal_type", "hobby"), ("goal_description", ""), ("goal_description", "   ")],
)
def test_invalid_goal_is_rejected(client: TestClient, new_url: str, field: str, value: str) -> None:
    response = client.post(f"{new_url}/goal", data=VALID_GOAL | {field: value})

    assert response.status_code == 422
    assert "No goal yet." in client.get(new_url).text


def test_goal_text_is_html_escaped(client: TestClient, new_url: str) -> None:
    goal = VALID_GOAL | {"goal_description": "</textarea><script>alert(1)</script>"}

    client.post(f"{new_url}/goal", data=goal)

    for url in (new_url, f"{new_url}/goal", "/"):
        assert "<script>" not in client.get(url).text


def test_job_description_fills_in_the_goal_form(
    client: TestClient, new_url: str, llm: FakeLLM
) -> None:
    client.post(f"{new_url}/skills", data={"skill_id": NODE_ID, "level": 3})
    job_reads(llm)

    response = client.post(f"{new_url}/goal/job", data={"text": JOB_TEXT})

    assert response.status_code == 200
    assert (
        goal_description(response.text) == "Become a backend engineer who builds Python services."
    )
    assert checked_goal_type(response.text) == "role"
    assert suggestions(response.text) == {
        PYTHON_ID: "Python The services are written in Python.",
        SQL_ID: "SQL The data lives in PostgreSQL.",
    }
    assert "The job description was not stored." in response.text
    prompt = llm.requests[0]["messages"][0]["content"]
    assert f"<job_description>{JOB_TEXT}</job_description>" in prompt
    assert "Skills the learner has: Node.js (level 3)" in prompt


def test_reading_a_job_description_stores_nothing(
    client: TestClient, new_url: str, llm: FakeLLM
) -> None:
    job_reads(llm)

    client.post(f"{new_url}/goal/job", data={"text": JOB_TEXT})

    assert "No goal yet." in client.get(new_url).text
    assert table_rows(client.get(f"{new_url}/gap").text, "missing-skills") == {}


def test_reviewed_goal_is_saved_with_its_ticked_skills(client: TestClient, new_url: str) -> None:
    form = VALID_GOAL | {"skill_ids": [NODE_ID, PYTHON_ID]}

    response = client.post(f"{new_url}/goal", data=form)

    assert response.status_code == 200
    assert set(table_rows(response.text, "missing-skills")) == {"JavaScript", "Node.js", "Python"}
    assert "Become a backend engineer" in response.text


def test_goal_with_a_skill_outside_the_catalogue_is_not_saved(
    client: TestClient, new_url: str
) -> None:
    response = client.post(f"{new_url}/goal", data=VALID_GOAL | {"skill_ids": 999_999})

    assert response.status_code == 404
    assert "No goal yet." in client.get(new_url).text


def test_job_answer_is_reduced_to_the_catalogue(
    client: TestClient, new_url: str, llm: FakeLLM
) -> None:
    llm.answers_json(
        {
            "goal_description": "  " + "G" * 1500,
            "skills": [
                {"skill_id": 999_999, "reason": "Invented."},
                {"skill_id": PYTHON_ID, "reason": "Real."},
                {"skill_id": PYTHON_ID, "reason": "Again."},
            ],
        }
    )

    page = client.post(f"{new_url}/goal/job", data={"text": JOB_TEXT}).text

    assert goal_description(page) == "G" * 1000
    assert suggestions(page) == {PYTHON_ID: "Python Again."}


def test_unusable_job_descriptions_are_refused(
    client: TestClient, new_url: str, llm: FakeLLM
) -> None:
    for text, message in (("   ", "Paste the job description first."), ("x" * 50_001, "50,000")):
        response = client.post(f"{new_url}/goal/job", data={"text": text})
        assert response.status_code == 200
        assert message in response.text
    assert llm.requests == []

    llm.answers_json({"goal_description": "", "skills": []})
    response = client.post(f"{new_url}/goal/job", data={"text": "Lunch menu: soup."})
    assert "could not find a job in that text" in response.text


def test_llm_failure_leaves_the_manual_goal_form_working(
    client: TestClient, new_url: str, llm: FakeLLM
) -> None:
    llm.raises(httpx2.ConnectError("simulated outage"))

    response = client.post(f"{new_url}/goal/job", data={"text": JOB_TEXT})

    assert response.status_code == 200
    assert "The job description was not read." in response.text
    assert "The assistant could not be reached." in response.text
    assert goal_description(response.text) == ""
    assert f'action="{new_url}/goal/job"' in response.text

    saved = client.post(f"{new_url}/goal", data=VALID_GOAL)
    assert "Become a backend engineer" in saved.text


def test_gap_assistant_waits_for_a_goal(client: TestClient, new_url: str, llm: FakeLLM) -> None:
    page = client.get(f"{new_url}/gap").text

    assert "Set your goal first" in page
    assert "Suggest skills for my goal" not in page
    assert client.post(f"{new_url}/goal-suggestions").status_code == 404
    assert llm.requests == []


def test_goal_errors(client: TestClient) -> None:
    assert client.get("/profiles/999/goal").status_code == 404
    assert client.post("/profiles/999/goal", data=VALID_GOAL).status_code == 404
    assert client.post("/profiles/999/goal/job", data={"text": JOB_TEXT}).status_code == 404
