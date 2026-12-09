"""HTML pages for profiles: skills, gap analysis, learning path and progress."""

from typing import Annotated

from fastapi import APIRouter, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse

from learnpath import services
from learnpath.db import SessionDep
from learnpath.models import GoalType
from learnpath.schemas import GoalSkillAdd, ProfileCreate, SkillAdd, SkillLevelUpdate
from learnpath.templating import templates

router = APIRouter()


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


@router.get("/", response_class=HTMLResponse)
def index(request: Request, session: SessionDep) -> HTMLResponse:
    """List every profile."""
    context = {"profiles": services.list_profiles(session)}
    return templates.TemplateResponse(request, "index.html", context)


@router.get("/profiles/new", response_class=HTMLResponse)
def new_profile(request: Request) -> HTMLResponse:
    """Show the "create profile" form."""
    return templates.TemplateResponse(request, "profile_form.html", {"goal_types": list(GoalType)})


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


@router.get("/profiles/{profile_id}/gap", response_class=HTMLResponse)
def show_gap(request: Request, session: SessionDep, profile_id: int) -> HTMLResponse:
    """Show which of the goal's skills the profile is missing."""
    profile = services.get_profile(session, profile_id)
    gap = services.get_gap(profile)
    context = {
        "profile": profile,
        "missing": [entry for entry in gap if entry.missing],
        "covered": [entry for entry in gap if not entry.missing],
        "available_skills": services.list_available_goal_skills(session, profile),
    }
    return templates.TemplateResponse(request, "gap.html", context)


@router.post("/profiles/{profile_id}/goal-skills")
def add_goal_skill(
    session: SessionDep, profile_id: int, data: Annotated[GoalSkillAdd, Form()]
) -> RedirectResponse:
    """Add a skill, and its prerequisites, to a profile's goal."""
    services.add_goal_skill(session, profile_id, data)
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
    context = {"profile": profile, "path": services.get_learning_path(session, profile)}
    return templates.TemplateResponse(request, "path.html", context)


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
def complete_step(
    session: SessionDep,
    profile_id: int,
    skill_id: int,
    data: Annotated[SkillLevelUpdate, Form()],
) -> RedirectResponse:
    """Mark a step as done at the level the learner reached."""
    services.complete_step(session, profile_id, skill_id, data)
    return _redirect_to_progress(profile_id)


@router.post("/profiles/{profile_id}/progress/{skill_id}/reopen")
def reopen_step(session: SessionDep, profile_id: int, skill_id: int) -> RedirectResponse:
    """Put a finished step back on the path."""
    services.reopen_step(session, profile_id, skill_id)
    return _redirect_to_progress(profile_id)
