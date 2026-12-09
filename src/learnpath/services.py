"""Business logic for profiles and their skills."""

from collections.abc import Sequence
from pathlib import Path

from pydantic import TypeAdapter
from sqlmodel import Session, col, select

from learnpath.models import Profile, ProfileBase, ProfileSkill, Skill
from learnpath.schemas import SkillAdd, SkillLevelUpdate, SkillRecord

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
    taken = {entry.skill_id for entry in profile.skills}
    statement = select(Skill).where(col(Skill.id).not_in(taken)).order_by(Skill.name)
    return session.exec(statement).all()


def add_skill(session: Session, profile_id: int, data: SkillAdd) -> ProfileSkill:
    """Put a catalogue skill on a profile; adding it again just updates the level."""
    profile = get_profile(session, profile_id)
    if session.get(Skill, data.skill_id) is None:
        raise NotFoundError(f"Skill {data.skill_id} does not exist.")
    entry = session.merge(
        ProfileSkill(profile_id=profile.id, skill_id=data.skill_id, level=data.level)
    )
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


def _get_profile_skill(session: Session, profile_id: int, skill_id: int) -> ProfileSkill:
    entry = session.get(ProfileSkill, (profile_id, skill_id))
    if entry is None:
        raise NotFoundError(f"Profile {profile_id} does not have skill {skill_id}.")
    return entry
