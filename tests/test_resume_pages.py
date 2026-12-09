"""Tests for starting a profile from a résumé, including what happens when the LLM fails."""

import re

import httpx2
from fastapi.testclient import TestClient

from tests.conftest import VALID_PROFILE, FakeLLM
from tests.test_gap_pages import visible_text
from tests.test_profile_skills import skill_levels

PYTHON_ID = 75
SQL_ID = 92
PDF = b"%PDF-1.4 a made-up resume"
RESUME_TEXT = "Ada Lovelace. Six years as a Python developer; daily SQL."


def resume_reads(llm: FakeLLM, name: str = "Ada Lovelace", years: int = 6) -> None:
    """Make the fake LLM find Python (level 4) and SQL (level 3) in the résumé."""
    llm.answers_json(
        {
            "name": name,
            "years_experience": years,
            "skills": [
                {"skill_id": PYTHON_ID, "level": 4, "evidence": "Six years as a Python developer"},
                {"skill_id": SQL_ID, "level": 3, "evidence": "Daily SQL"},
            ],
        }
    )


def field_value(page: str, field: str) -> str:
    """Return the `value` of the create form's input with the given name."""
    return re.search(rf'name="{field}"[^>]*?value="(.*?)"', page, flags=re.DOTALL)[1]


def draft_skills(page: str) -> dict[str, tuple[str, str]]:
    """Read the résumé skills table into `{skill name: (evidence, selected choice)}`."""
    rows = re.findall(r"<tr>\s*<td>(.*?)</td>\s*<td[^>]*>(.*?)</td>(.*?)</tr>", page, re.DOTALL)
    return {
        name: (visible_text(evidence), re.search(r'value="([^"]*)" selected', row)[1])
        for name, evidence, row in rows
    }


def test_create_form_offers_the_resume_upload(client: TestClient) -> None:
    page = client.get("/profiles/new").text

    assert 'action="/profiles/new/resume"' in page
    assert 'enctype="multipart/form-data"' in page
    assert "is not stored" in page


def test_pasted_resume_fills_in_the_form(client: TestClient, llm: FakeLLM) -> None:
    resume_reads(llm)

    response = client.post("/profiles/new/resume", data={"text": RESUME_TEXT})

    assert response.status_code == 200
    assert field_value(response.text, "name") == "Ada Lovelace"
    assert field_value(response.text, "years_experience") == "6"
    assert draft_skills(response.text) == {
        "Python": ("Six years as a Python developer", f"{PYTHON_ID}:4"),
        "SQL": ("Daily SQL", f"{SQL_ID}:3"),
    }
    assert "Your résumé was not stored." in response.text
    assert f"<resume>{RESUME_TEXT}</resume>" in llm.requests[0]["messages"][0]["content"][0]["text"]


def test_uploaded_pdf_is_sent_to_the_assistant_as_a_document(
    client: TestClient, llm: FakeLLM
) -> None:
    resume_reads(llm)

    response = client.post(
        "/profiles/new/resume", files={"file": ("cv.pdf", PDF, "application/pdf")}
    )

    assert field_value(response.text, "name") == "Ada Lovelace"
    document, text = llm.requests[0]["messages"][0]["content"]
    assert document["type"] == "document"
    assert document["source"]["media_type"] == "application/pdf"
    assert f"{PYTHON_ID} | Python | builds on: nothing" in text["text"]


def test_reading_a_resume_stores_nothing(client: TestClient, llm: FakeLLM) -> None:
    resume_reads(llm)

    client.post("/profiles/new/resume", data={"text": RESUME_TEXT})

    assert "No profiles yet." in client.get("/").text


def test_profile_is_created_with_the_reviewed_skills(client: TestClient) -> None:
    form = VALID_PROFILE | {"skill_levels": [f"{PYTHON_ID}:5", "", f"{SQL_ID}:3"]}

    response = client.post("/profiles", data=form)

    assert response.status_code == 200
    assert skill_levels(response.text) == {"Python": 5, "SQL": 3}


def test_skills_set_to_do_not_add_are_left_out(client: TestClient) -> None:
    response = client.post("/profiles", data=VALID_PROFILE | {"skill_levels": ["", ""]})

    assert skill_levels(response.text) == {}


def test_invalid_skill_choices_are_rejected(client: TestClient) -> None:
    for choice in ("Python", f"{PYTHON_ID}:9", f"{PYTHON_ID}:high"):
        response = client.post("/profiles", data=VALID_PROFILE | {"skill_levels": choice})
        assert response.status_code == 422

    assert (
        client.post("/profiles", data=VALID_PROFILE | {"skill_levels": "999999:3"}).status_code
        == 404
    )
    assert "No profiles yet." in client.get("/").text


def test_answer_outside_the_form_limits_is_pulled_back_inside(
    client: TestClient, llm: FakeLLM
) -> None:
    llm.answers_json(
        {
            "name": "  " + "A" * 150,
            "years_experience": 99,
            "skills": [
                {"skill_id": PYTHON_ID, "level": 9, "evidence": "x"},
                {"skill_id": SQL_ID, "level": 0, "evidence": "x"},
                {"skill_id": 999_999, "level": 3, "evidence": "Not in the catalogue"},
                {"skill_id": PYTHON_ID, "level": 2, "evidence": "Repeated"},
            ],
        }
    )

    page = client.post("/profiles/new/resume", data={"text": RESUME_TEXT}).text

    assert field_value(page, "name") == "A" * 100
    assert field_value(page, "years_experience") == "60"
    assert draft_skills(page) == {
        "Python": ("Repeated", f"{PYTHON_ID}:2"),
        "SQL": ("x", f"{SQL_ID}:1"),
    }


def test_resume_without_name_years_or_skills_leaves_the_form_empty(
    client: TestClient, llm: FakeLLM
) -> None:
    llm.answers_json({"name": "", "years_experience": 0, "skills": []})

    page = client.post("/profiles/new/resume", data={"text": RESUME_TEXT}).text

    assert field_value(page, "name") == ""
    assert field_value(page, "years_experience") == ""
    assert "found no skills from the catalogue" in page


def test_text_from_the_model_is_html_escaped(client: TestClient, llm: FakeLLM) -> None:
    resume_reads(llm, name='"><script>alert(1)</script>')

    page = client.post("/profiles/new/resume", data={"text": RESUME_TEXT}).text

    assert "<script>" not in page


def test_unusable_resumes_are_refused_without_calling_the_assistant(
    client: TestClient, llm: FakeLLM
) -> None:
    cases = [
        ({"data": {"text": "   "}}, "Choose a PDF or paste your résumé as text."),
        ({"files": {"file": ("cv.docx", b"PK not a pdf", "application/pdf")}}, "not a PDF"),
        ({"files": {"file": ("cv.pdf", PDF + b"0" * 5 * 1024 * 1024, "application/pdf")}}, "5 MB"),
        ({"data": {"text": "x" * 50_001}}, "50,000 characters"),
    ]

    for request, message in cases:
        response = client.post("/profiles/new/resume", **request)
        assert response.status_code == 200
        assert message in response.text
        assert 'action="/profiles"' in response.text

    assert llm.requests == []


def test_llm_failure_leaves_the_manual_form_working(client: TestClient, llm: FakeLLM) -> None:
    llm.raises(httpx2.ReadTimeout("simulated timeout"))

    response = client.post("/profiles/new/resume", data={"text": RESUME_TEXT})

    assert response.status_code == 200
    assert "Your résumé was not read." in response.text
    assert "The assistant took too long to answer." in response.text
    assert field_value(response.text, "name") == ""
    assert 'action="/profiles/new/resume"' in response.text

    created = client.post("/profiles", data=VALID_PROFILE)
    assert "Ada" in created.text
