"""Tests for the goal advisor: what it sends to the LLM and how it handles failures."""

import logging

import httpx2
import pytest

from learnpath.llm import AdvisorError, AdvisorRequest, CatalogueEntry, GoalAdvisor
from tests.conftest import FakeLLM

REQUEST = AdvisorRequest(
    goal_type="role",
    goal_description="Become a backend engineer",
    years_experience=3,
    known_skills=["JavaScript (level 4)"],
    goal_skills=["SQL"],
    catalogue=[
        CatalogueEntry(skill_id=75, name="Python", builds_on=None),
        CatalogueEntry(skill_id=14, name="PostgreSQL", builds_on="SQL"),
    ],
)


def test_returns_the_validated_suggestions(advisor: GoalAdvisor, llm: FakeLLM) -> None:
    llm.suggests((75, "Python is the usual backend language."), summary="Start with Python.")

    answer = advisor.suggest_skills(REQUEST)

    assert answer.summary == "Start with Python."
    assert [(pick.skill_id, pick.reason) for pick in answer.skills] == [
        (75, "Python is the usual backend language.")
    ]


def test_request_carries_the_learner_and_the_catalogue(advisor: GoalAdvisor, llm: FakeLLM) -> None:
    llm.suggests()

    advisor.suggest_skills(REQUEST)

    (sent,) = llm.requests
    prompt = sent["messages"][0]["content"]
    assert "<goal>Become a backend engineer</goal>" in prompt
    assert "JavaScript (level 4)" in prompt
    assert "14 | PostgreSQL | builds on: SQL" in prompt
    assert "75 | Python | builds on: nothing" in prompt
    assert sent["model"] == "claude-opus-5-5"
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["fallbacks"] == "default"


@pytest.mark.parametrize(
    ("status_code", "error_type", "message"),
    [
        (401, "authentication_error", "The API key was rejected."),
        (403, "permission_error", "The API key was rejected."),
        (429, "rate_limit_error", "The assistant is busy right now."),
        (400, "invalid_request_error", "The assistant returned an error (400)."),
        (500, "api_error", "The assistant returned an error (500)."),
        (529, "overloaded_error", "The assistant returned an error (529)."),
    ],
)
def test_api_errors_become_advisor_errors(
    advisor: GoalAdvisor, llm: FakeLLM, status_code: int, error_type: str, message: str
) -> None:
    llm.fails_with_status(status_code, error_type)

    with pytest.raises(AdvisorError, match=message.replace("(", r"\(").replace(")", r"\)")):
        advisor.suggest_skills(REQUEST)


@pytest.mark.parametrize(
    ("error", "message"),
    [
        (httpx2.ReadTimeout("simulated timeout"), "The assistant took too long to answer."),
        (httpx2.ConnectError("simulated outage"), "The assistant could not be reached."),
    ],
)
def test_network_failures_become_advisor_errors(
    advisor: GoalAdvisor, llm: FakeLLM, error: Exception, message: str
) -> None:
    llm.raises(error)

    with pytest.raises(AdvisorError, match=message):
        advisor.suggest_skills(REQUEST)


@pytest.mark.parametrize(
    "text",
    [
        "Sure! Here are some skills you could learn.",
        '{"summary": "No skills key"}',
        '{"summary": "Wrong type", "skills": [{"skill_id": "Python", "reason": "x"}]}',
    ],
)
def test_malformed_answers_become_advisor_errors(
    advisor: GoalAdvisor, llm: FakeLLM, text: str
) -> None:
    llm.answers_text(text)

    with pytest.raises(AdvisorError, match="not in the expected format"):
        advisor.suggest_skills(REQUEST)


def test_refusal_with_an_answer_becomes_an_advisor_error(
    advisor: GoalAdvisor, llm: FakeLLM
) -> None:
    llm.answers_text('{"summary": "", "skills": []}', stop_reason="refusal")

    with pytest.raises(AdvisorError, match="declined"):
        advisor.suggest_skills(REQUEST)


def test_refusal_without_an_answer_becomes_an_advisor_error(
    advisor: GoalAdvisor, llm: FakeLLM
) -> None:
    llm.answers_text("", stop_reason="refusal")

    with pytest.raises(AdvisorError):
        advisor.suggest_skills(REQUEST)


def test_advisor_without_a_client_reports_it_is_not_set_up() -> None:
    with pytest.raises(AdvisorError, match="not set up"):
        GoalAdvisor(client=None, model="claude-opus-5-5").suggest_skills(REQUEST)


@pytest.mark.parametrize("text", ['{"summary": "Start with', '{"summary": "Done", "skills": []}'])
def test_cut_off_answer_becomes_an_advisor_error(
    advisor: GoalAdvisor, llm: FakeLLM, text: str
) -> None:
    llm.answers_text(text, stop_reason="max_tokens")

    with pytest.raises(AdvisorError):
        advisor.suggest_skills(REQUEST)


def test_failures_are_logged_without_request_data(
    advisor: GoalAdvisor, llm: FakeLLM, caplog: pytest.LogCaptureFixture
) -> None:
    llm.fails_with_status(401, "authentication_error")

    with caplog.at_level(logging.WARNING, logger="learnpath.llm"), pytest.raises(AdvisorError):
        advisor.suggest_skills(REQUEST)

    assert "AuthenticationError" in caplog.text
    assert "not-a-real-key" not in caplog.text
    assert "backend engineer" not in caplog.text
