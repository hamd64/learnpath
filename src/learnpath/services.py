"""Business logic for profiles, their skills and their goals."""

from collections.abc import Collection, Sequence
from pathlib import Path

from pydantic import TypeAdapter
from sqlmodel import Session, col, select

from learnpath.gap import GapEntry, analyse_gap, prerequisite_ids
from learnpath.models import GoalSkill, Profile, ProfileBase, ProfileSkill, Skill
from learnpath.path import LearningPath, build_path
from learnpath.schemas import GoalSkillAdd, SkillAdd, SkillLevelUpdate, SkillRecord

_skill_records = TypeAdapter(list[SkillRecord])


class NotFoundError(LookupError):
    """Raised when a profile or skill does not exist."""


def load_skill_records(path: Path) -> list[SkillRecord]:
    """Read and validate the skill catalogue file."""
    return _skill_records.validate_json(path.read_bytes())


def seed_skills(session: Session, records: Sequence[SkillRecord]) -> None:
    """Insert or update the catalogue; safe to run on every startup."""
    for record in records:
        session.merge(Skill.model_validate(record, from_attributes=True))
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


def add_goal_skill(session: Session, profile_id: int, data: GoalSkillAdd) -> None:
    """Add a skill to a profile's goal, together with its prerequisites from the graph."""
    profile = get_profile(session, profile_id)
    skill = _get_skill(session, data.skill_id)
    for skill_id in (skill.id, *prerequisite_ids(skill.id, _parent_ids(session))):
        session.merge(GoalSkill(profile_id=profile.id, skill_id=skill_id))
    session.commit()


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
    return build_path(missing, _parent_ids(session), profile.hours_per_week)


def _parent_ids(session: Session) -> dict[int, int | None]:
    """Return the skill graph as `{skill id: parent id}`."""
    return dict(session.exec(select(Skill.id, Skill.parent_id)).all())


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
