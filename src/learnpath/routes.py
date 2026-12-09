"""HTML pages for profiles: skills, gap analysis, learning path and progress."""

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from learnpath import services
from learnpath.db import SessionDep
from learnpath.llm import Advisor, AdvisorError
from learnpath.models import GoalType, Profile
from learnpath.schemas import (
    GoalSet,
    GoalSkillsAdd,
    JobDescription,
    ProfileCreate,
    ResumeUpload,
    SkillAdd,
    SkillLevelUpdate,
    StudyTimeLog,
)
from learnpath.templating import templates

router = APIRouter()


def get_advisor(request: Request) -> Advisor:
    """Return the app's goal advisor."""
    return request.app.state.advisor


AdvisorDep = Annotated[Advisor, Depends(get_advisor)]


def _redirect_to_profile(profile_id: int) -> RedirectResponse:
    """Send the browser back to the profile page after a form post."""
    return RedirectResponse(f"/profiles/{profile_id}", status_code=status.HTTP_303_SEE_OTHER)


def _redirect_to_gap(profile_id: int) -> RedirectResponse:
    """Send the browser back to the gap analysis page after a form post."""
    return RedirectResponse(f"/profiles/{profile_id}/gap", status_code=status.HTTP_303_SEE_OTHER)


def _redirect_to_progress(profile_id: int) -> RedirectResponse:
    """Send the browser back to the progress page after a form post."""
    url = f"/profiles/{profile_id}/progress"
    return RedirectResponse(url, status_code=status.HTTP_303_SEE_OTHER)


def _goal_context(profile: Profile) -> dict[str, object]:
    """Build what the goal page shows for a profile."""
    return {"profile": profile, "goal_types": list(GoalType)}


def _gap_context(session: SessionDep, profile: Profile) -> dict[str, object]:
    """Build what the gap page shows for a profile."""
    gap = services.get_gap(profile)
    return {
        "profile": profile,
        "missing": [entry for entry in gap if entry.missing],
        "covered": [entry for entry in gap if not entry.missing],
        "available_skills": services.list_available_goal_skills(session, profile),
    }


def _path_context(session: SessionDep, profile: Profile) -> dict[str, object]:
    """Build what the learning path page shows for a profile."""
    return {
        "profile": profile,
        "path": services.get_learning_path(session, profile),
        "reasons": {estimate.skill_id: estimate.reason for estimate in profile.hour_estimates},
    }


@router.get("/", response_class=HTMLResponse)
def index(request: Request, session: SessionDep) -> HTMLResponse:
    """List every profile."""
    context = {"profiles": services.list_profiles(session)}
    return templates.TemplateResponse(request, "index.html", context)


@router.get("/profiles/new", response_class=HTMLResponse)
def new_profile(request: Request) -> HTMLResponse:
    """Show the "create profile" form."""
    return templates.TemplateResponse(request, "profile_form.html")


@router.post("/profiles/new/resume", response_class=HTMLResponse)
def read_resume(
    request: Request,
    session: SessionDep,
    advisor: AdvisorDep,
    data: Annotated[ResumeUpload, Form()],
) -> HTMLResponse:
    """Show the "create profile" form filled in from a résumé, or why it could not be read."""
    context: dict[str, object] = {}
    pdf = data.file.file.read(services.MAX_RESUME_BYTES + 1) if data.file else None
    try:
        context["draft"] = services.draft_profile_from_resume(session, advisor, pdf, data.text)
    except (services.ResumeError, AdvisorError) as exc:
        context["resume_error"] = str(exc)
    return templates.TemplateResponse(request, "profile_form.html", context)


@router.post("/profiles")
def create_profile(session: SessionDep, data: Annotated[ProfileCreate, Form()]) -> RedirectResponse:
    """Create a profile from the submitted form."""
    profile = services.create_profile(session, data)
    return _redirect_to_profile(profile.id)


@router.get("/profiles/{profile_id}", response_class=HTMLResponse)
def show_profile(request: Request, session: SessionDep, profile_id: int) -> HTMLResponse:
    """Show a profile with its skills."""
    profile = services.get_profile(session, profile_id)
    context = {
        "profile": profile,
        "available_skills": services.list_available_skills(session, profile),
    }
    return templates.TemplateResponse(request, "profile.html", context)


@router.post("/profiles/{profile_id}/skills")
def add_skill(
    session: SessionDep, profile_id: int, data: Annotated[SkillAdd, Form()]
) -> RedirectResponse:
    """Add a catalogue skill to a profile."""
    services.add_skill(session, profile_id, data)
    return _redirect_to_profile(profile_id)


@router.post("/profiles/{profile_id}/skills/{skill_id}")
def update_skill_level(
    session: SessionDep,
    profile_id: int,
    skill_id: int,
    data: Annotated[SkillLevelUpdate, Form()],
) -> RedirectResponse:
    """Change the level of a skill on a profile."""
    services.update_skill_level(session, profile_id, skill_id, data)
    return _redirect_to_profile(profile_id)


@router.post("/profiles/{profile_id}/skills/{skill_id}/delete")
def remove_skill(session: SessionDep, profile_id: int, skill_id: int) -> RedirectResponse:
    """Remove a skill from a profile."""
    services.remove_skill(session, profile_id, skill_id)
    return _redirect_to_profile(profile_id)


@router.get("/profiles/{profile_id}/goal", response_class=HTMLResponse)
def show_goal(request: Request, session: SessionDep, profile_id: int) -> HTMLResponse:
    """Show the form that sets or changes a profile's goal."""
    profile = services.get_profile(session, profile_id)
    return templates.TemplateResponse(request, "goal.html", _goal_context(profile))


@router.post("/profiles/{profile_id}/goal/job", response_class=HTMLResponse)
def read_job_description(
    request: Request,
    session: SessionDep,
    advisor: AdvisorDep,
    profile_id: int,
    data: Annotated[JobDescription, Form()],
) -> HTMLResponse:
    """Show the goal form filled in from a job description, or why it could not be read."""
    profile = services.get_profile(session, profile_id)
    context = _goal_context(profile)
    try:
        context["draft"] = services.draft_goal_from_job(session, profile, advisor, data.text)
    except (services.JobDescriptionError, AdvisorError) as exc:
        context["job_error"] = str(exc)
    return templates.TemplateResponse(request, "goal.html", context)


@router.post("/profiles/{profile_id}/goal")
def set_goal(
    session: SessionDep, profile_id: int, data: Annotated[GoalSet, Form()]
) -> RedirectResponse:
    """Save a profile's goal and move on to the gap analysis."""
    services.set_goal(session, profile_id, data)
    return _redirect_to_gap(profile_id)


@router.get("/profiles/{profile_id}/gap", response_class=HTMLResponse)
def show_gap(request: Request, session: SessionDep, profile_id: int) -> HTMLResponse:
    """Show which of the goal's skills the profile is missing."""
    profile = services.get_profile(session, profile_id)
    return templates.TemplateResponse(request, "gap.html", _gap_context(session, profile))


@router.post("/profiles/{profile_id}/goal-suggestions", response_class=HTMLResponse)
def suggest_goal_skills(
    request: Request, session: SessionDep, advisor: AdvisorDep, profile_id: int
) -> HTMLResponse:
    """Show the gap page with the advisor's suggestions, or why it could not give any."""
    profile = services.get_profile(session, profile_id)
    context = _gap_context(session, profile)
    try:
        context["advice"] = services.suggest_goal_skills(session, profile, advisor)
    except AdvisorError as exc:
        context["advisor_error"] = str(exc)
    return templates.TemplateResponse(request, "gap.html", context)


@router.post("/profiles/{profile_id}/goal-skills")
def add_goal_skills(
    session: SessionDep, profile_id: int, data: Annotated[GoalSkillsAdd, Form()]
) -> RedirectResponse:
    """Add skills, and their prerequisites, to a profile's goal."""
    services.add_goal_skills(session, profile_id, data)
    return _redirect_to_gap(profile_id)


@router.post("/profiles/{profile_id}/goal-skills/{skill_id}/delete")
def remove_goal_skill(session: SessionDep, profile_id: int, skill_id: int) -> RedirectResponse:
    """Remove a skill from a profile's goal."""
    services.remove_goal_skill(session, profile_id, skill_id)
    return _redirect_to_gap(profile_id)


@router.get("/profiles/{profile_id}/path", response_class=HTMLResponse)
def show_path(request: Request, session: SessionDep, profile_id: int) -> HTMLResponse:
    """Show the ordered steps that close the profile's gap."""
    profile = services.get_profile(session, profile_id)
    return templates.TemplateResponse(request, "path.html", _path_context(session, profile))


@router.post("/profiles/{profile_id}/path/estimates", response_class=HTMLResponse)
def estimate_path_hours(
    request: Request, session: SessionDep, advisor: AdvisorDep, profile_id: int
) -> HTMLResponse:
    """Show the path with the advisor's hours, or why it could not estimate them."""
    profile = services.get_profile(session, profile_id)
    advisor_error = None
    try:
        services.estimate_path_hours(session, profile, advisor)
    except AdvisorError as exc:
        advisor_error = str(exc)
    context = _path_context(session, profile) | {"advisor_error": advisor_error}
    return templates.TemplateResponse(request, "path.html", context)


@router.post("/profiles/{profile_id}/path/estimates/delete")
def clear_hour_estimates(session: SessionDep, profile_id: int) -> RedirectResponse:
    """Go back to the standard hours for every step."""
    services.clear_hour_estimates(session, profile_id)
    return RedirectResponse(f"/profiles/{profile_id}/path", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/profiles/{profile_id}/progress", response_class=HTMLResponse)
def show_progress(request: Request, session: SessionDep, profile_id: int) -> HTMLResponse:
    """Show finished steps, the next step and any change to the plan."""
    profile = services.get_profile(session, profile_id)
    context = {"profile": profile, "progress": services.get_progress(session, profile)}
    return templates.TemplateResponse(request, "progress.html", context)


@router.post("/profiles/{profile_id}/progress/plan")
def confirm_plan(session: SessionDep, profile_id: int) -> RedirectResponse:
    """Start tracking the current path, or accept the changes to it."""
    services.confirm_plan(session, profile_id)
    return _redirect_to_progress(profile_id)


@router.post("/profiles/{profile_id}/progress/{skill_id}/complete")
def complete_step(session: SessionDep, profile_id: int, skill_id: int) -> RedirectResponse:
    """Mark a step as done."""
    services.complete_step(session, profile_id, skill_id)
    return _redirect_to_progress(profile_id)


@router.post("/profiles/{profile_id}/progress/{skill_id}/reopen")
def reopen_step(session: SessionDep, profile_id: int, skill_id: int) -> RedirectResponse:
    """Put a finished step back on the path."""
    services.reopen_step(session, profile_id, skill_id)
    return _redirect_to_progress(profile_id)


@router.post("/profiles/{profile_id}/progress/{skill_id}/sessions")
def log_study_time(
    session: SessionDep,
    profile_id: int,
    skill_id: int,
    data: Annotated[StudyTimeLog, Form()],
) -> RedirectResponse:
    """Log time studied for a step."""
    services.log_study_time(session, profile_id, skill_id, data)
    return _redirect_to_progress(profile_id)


@router.post("/profiles/{profile_id}/progress/sessions/{session_id}/delete")
def remove_study_session(session: SessionDep, profile_id: int, session_id: int) -> RedirectResponse:
    """Remove a logged study session."""
    services.remove_study_session(session, profile_id, session_id)
    return _redirect_to_progress(profile_id)
