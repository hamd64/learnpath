"""Business logic for profiles: skills, goals, learning path and progress."""

from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter
from sqlmodel import Session, col, select

from learnpath.gap import GapEntry, analyse_gap, prerequisite_ids
from learnpath.llm import AdvisorRequest, CatalogueEntry, GoalAdvisor
from learnpath.models import (
    GoalSkill,
    Profile,
    ProfileBase,
    ProfileSkill,
    Skill,
    StackTier,
    TrackedStep,
)
from learnpath.path import LearningPath, StackTiers, build_path
from learnpath.progress import DoneStep, Progress, check_progress
from learnpath.schemas import (
    GoalSkillsAdd,
    SkillAdd,
    SkillLevelUpdate,
    SkillRecord,
    StackTierRecord,
)

_skill_records = TypeAdapter(list[SkillRecord])
_stack_tier_records = TypeAdapter(list[StackTierRecord])


class NotFoundError(LookupError):
    """Raised when a profile or skill does not exist."""


@dataclass(frozen=True, slots=True)
class Suggestion:
    """A catalogue skill the advisor recommends for a goal."""

    skill: Skill
    reason: str


@dataclass(frozen=True, slots=True)
class GoalSuggestions:
    """The advisor's recommendations, reduced to skills the catalogue really has."""

    summary: str
    suggestions: tuple[Suggestion, ...]


def load_skill_records(path: Path) -> list[SkillRecord]:
    """Read and validate the skill catalogue file."""
    return _skill_records.validate_json(path.read_bytes())


def seed_skills(session: Session, records: Sequence[SkillRecord]) -> None:
    """Insert or update the catalogue; safe to run on every startup."""
    for record in records:
        session.merge(Skill.model_validate(record, from_attributes=True))
    session.commit()


def load_stack_tier_records(path: Path) -> list[StackTierRecord]:
    """Read and validate the stack tiers file."""
    return _stack_tier_records.validate_json(path.read_bytes())


def seed_stack_tiers(session: Session, records: Sequence[StackTierRecord]) -> None:
    """Insert or update the stack tiers; stacks missing from the catalogue are skipped."""
    ids = dict(session.exec(select(Skill.name, Skill.id)).all())
    for record in records:
        for distance, names in record.by_distance().items():
            for name in names:
                if record.home in ids and name in ids:
                    tier = StackTier(
                        home_id=ids[record.home], skill_id=ids[name], distance=distance
                    )
                    session.merge(tier)
    session.commit()


def list_profiles(session: Session) -> Sequence[Profile]:
    """Return every profile, ordered by name."""
    return session.exec(select(Profile).order_by(Profile.name)).all()


def get_profile(session: Session, profile_id: int) -> Profile:
    """Return one profile, or raise `NotFoundError`."""
    profile = session.get(Profile, profile_id)
    if profile is None:
        raise NotFoundError(f"Profile {profile_id} does not exist.")
    return profile


def create_profile(session: Session, data: ProfileBase) -> Profile:
    """Store a new profile."""
    profile = Profile.model_validate(data)
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile


def list_available_skills(session: Session, profile: Profile) -> Sequence[Skill]:
    """Return the catalogue skills the profile does not have yet, ordered by name."""
    return _skills_excluding(session, {entry.skill_id for entry in profile.skills})


def add_skill(session: Session, profile_id: int, data: SkillAdd) -> ProfileSkill:
    """Put a catalogue skill on a profile; adding it again just updates the level."""
    profile = get_profile(session, profile_id)
    skill = _get_skill(session, data.skill_id)
    entry = session.merge(ProfileSkill(profile_id=profile.id, skill_id=skill.id, level=data.level))
    session.commit()
    return entry


def update_skill_level(
    session: Session, profile_id: int, skill_id: int, data: SkillLevelUpdate
) -> ProfileSkill:
    """Change the level of a skill already on a profile."""
    entry = _get_profile_skill(session, profile_id, skill_id)
    entry.level = data.level
    session.add(entry)
    session.commit()
    return entry


def remove_skill(session: Session, profile_id: int, skill_id: int) -> None:
    """Take a skill off a profile."""
    session.delete(_get_profile_skill(session, profile_id, skill_id))
    session.commit()


def list_available_goal_skills(session: Session, profile: Profile) -> Sequence[Skill]:
    """Return the catalogue skills not yet part of the profile's goal, ordered by name."""
    return _skills_excluding(session, {entry.skill_id for entry in profile.goal_skills})


def add_goal_skills(session: Session, profile_id: int, data: GoalSkillsAdd) -> None:
    """Add skills to a profile's goal, together with their prerequisites from the graph."""
    profile = get_profile(session, profile_id)
    parents = _parent_ids(session)
    for picked_id in data.skill_ids:
        skill = _get_skill(session, picked_id)
        for skill_id in (skill.id, *prerequisite_ids(skill.id, parents)):
            session.merge(GoalSkill(profile_id=profile.id, skill_id=skill_id))
    session.commit()


def suggest_goal_skills(
    session: Session, profile: Profile, advisor: GoalAdvisor
) -> GoalSuggestions:
    """Ask the advisor which skills the profile's goal needs.

    Only skills not yet in the goal are offered to the advisor, and anything
    it returns that is not among them is dropped. Raises `AdvisorError` when
    the advisor fails.
    """
    candidates = {skill.id: skill for skill in list_available_goal_skills(session, profile)}
    names = dict(session.exec(select(Skill.id, Skill.name)).all())
    request = AdvisorRequest(
        goal_type=profile.goal_type.value,
        goal_description=profile.goal_description,
        years_experience=profile.years_experience,
        known_skills=[f"{entry.skill.name} (level {entry.level})" for entry in profile.skills],
        goal_skills=[entry.skill.name for entry in profile.goal_skills],
        catalogue=[
            CatalogueEntry(skill.id, skill.name, names.get(skill.parent_id))
            for skill in candidates.values()
        ],
    )
    answer = advisor.suggest_skills(request)
    # Keyed by skill id, so a skill the advisor repeats is kept once.
    usable = {
        pick.skill_id: Suggestion(skill=candidates[pick.skill_id], reason=pick.reason)
        for pick in answer.skills
        if pick.skill_id in candidates
    }
    return GoalSuggestions(summary=answer.summary, suggestions=tuple(usable.values()))


def remove_goal_skill(session: Session, profile_id: int, skill_id: int) -> None:
    """Take a skill out of a profile's goal."""
    entry = session.get(GoalSkill, (profile_id, skill_id))
    if entry is None:
        raise NotFoundError(f"Skill {skill_id} is not part of profile {profile_id}'s goal.")
    session.delete(entry)
    session.commit()


def get_gap(profile: Profile) -> list[GapEntry]:
    """Compare the profile's goal skills with the skills it has, ordered by name."""
    goal_skills = sorted((entry.skill for entry in profile.goal_skills), key=lambda s: s.name)
    levels = {entry.skill_id: entry.level for entry in profile.skills}
    return analyse_gap(goal_skills, levels)


def get_learning_path(session: Session, profile: Profile) -> LearningPath:
    """Order the profile's missing goal skills into a schedule at its weekly pace."""
    missing = [entry.skill for entry in get_gap(profile) if entry.missing]
    known_ids = {entry.skill_id for entry in profile.skills}
    return build_path(
        missing, known_ids, _parent_ids(session), _stack_tiers(session), profile.hours_per_week
    )


def get_progress(session: Session, profile: Profile) -> Progress:
    """Compare the profile's current path with the plan it confirmed."""
    covered_ids = {entry.skill.id for entry in get_gap(profile) if not entry.missing}
    done = [
        DoneStep(skill=step.skill, completed_at=step.completed_at)
        for step in profile.tracked_steps
        if step.completed_at is not None and step.skill_id in covered_ids
    ]
    planned = [step.skill for step in profile.tracked_steps]
    return check_progress(get_learning_path(session, profile), planned, done)


def confirm_plan(session: Session, profile_id: int) -> None:
    """Make the current path the confirmed plan: track new steps, forget dropped ones."""
    profile = get_profile(session, profile_id)
    progress = get_progress(session, profile)
    for step in progress.added:
        session.add(TrackedStep(profile_id=profile.id, skill_id=step.skill.id))
    for skill in progress.dropped:
        session.delete(session.get(TrackedStep, (profile.id, skill.id)))
    session.commit()


def complete_step(session: Session, profile_id: int, skill_id: int, data: SkillLevelUpdate) -> None:
    """Finish a step: record when, and put the skill on the profile at the level reached."""
    profile = get_profile(session, profile_id)
    path = get_learning_path(session, profile)
    if skill_id not in {step.skill.id for step in path.steps}:
        raise NotFoundError(f"Skill {skill_id} is not a step on profile {profile_id}'s path.")
    session.merge(
        TrackedStep(profile_id=profile.id, skill_id=skill_id, completed_at=datetime.now(UTC))
    )
    session.merge(ProfileSkill(profile_id=profile.id, skill_id=skill_id, level=data.level))
    session.commit()


def reopen_step(session: Session, profile_id: int, skill_id: int) -> None:
    """Undo a finished step: it goes back on the path and the skill leaves the profile."""
    step = session.get(TrackedStep, (profile_id, skill_id))
    if step is None or step.completed_at is None:
        raise NotFoundError(f"Profile {profile_id} has not finished a step for skill {skill_id}.")
    step.completed_at = None
    session.add(step)
    skill = session.get(ProfileSkill, (profile_id, skill_id))
    if skill is not None:
        session.delete(skill)
    session.commit()


def _parent_ids(session: Session) -> dict[int, int | None]:
    """Return the skill graph as `{skill id: parent id}`."""
    return dict(session.exec(select(Skill.id, Skill.parent_id)).all())


def _stack_tiers(session: Session) -> StackTiers:
    """Return the stack tiers table as `{(home skill id, other skill id): distance}`."""
    return {
        (tier.home_id, tier.skill_id): tier.distance for tier in session.exec(select(StackTier))
    }


def _get_skill(session: Session, skill_id: int) -> Skill:
    skill = session.get(Skill, skill_id)
    if skill is None:
        raise NotFoundError(f"Skill {skill_id} does not exist.")
    return skill


def _get_profile_skill(session: Session, profile_id: int, skill_id: int) -> ProfileSkill:
    entry = session.get(ProfileSkill, (profile_id, skill_id))
    if entry is None:
        raise NotFoundError(f"Profile {profile_id} does not have skill {skill_id}.")
    return entry


def _skills_excluding(session: Session, skill_ids: Collection[int]) -> Sequence[Skill]:
    statement = select(Skill).where(col(Skill.id).not_in(skill_ids)).order_by(Skill.name)
    return session.exec(statement).all()
