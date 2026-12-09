"""Business logic for profiles: skills, goals, learning path and progress."""

from collections import Counter
from collections.abc import Collection, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from pydantic import TypeAdapter
from sqlmodel import Session, col, select

from learnpath.gap import GapEntry, analyse_gap, prerequisite_ids
from learnpath.llm import (
    Advisor,
    CatalogueEntry,
    GoalSkillsRequest,
    HoursRequest,
    JobRequest,
    ResumeRequest,
    StepBrief,
)
from learnpath.models import (
    MAX_GOAL_LENGTH,
    MAX_NAME_LENGTH,
    MAX_YEARS_EXPERIENCE,
    Goal,
    GoalSkill,
    GoalType,
    HourEstimate,
    Profile,
    ProfileSkill,
    Skill,
    StackTier,
    StudySession,
    TrackedStep,
)
from learnpath.path import LearningPath, StackTiers, build_path
from learnpath.progress import DoneStep, Progress, check_progress
from learnpath.schemas import (
    COMPLETED_LEVEL,
    MAX_LEVEL,
    MIN_LEVEL,
    GoalSet,
    GoalSkillsAdd,
    ProfileCreate,
    SkillAdd,
    SkillLevelUpdate,
    SkillRecord,
    StackTierRecord,
    StudyTimeLog,
)

_skill_records = TypeAdapter(list[SkillRecord])
_stack_tier_records = TypeAdapter(list[StackTierRecord])


MAX_RESUME_BYTES = 5 * 1024 * 1024
MAX_RESUME_CHARACTERS = 50_000
MAX_JOB_CHARACTERS = 50_000
PDF_SIGNATURE = b"%PDF-"

MIN_STEP_HOURS = 5
MAX_STEP_HOURS = 120


class NotFoundError(LookupError):
    """Raised when a profile or skill does not exist."""


class ResumeError(ValueError):
    """Raised when a submitted résumé cannot be used; the message is safe to show a user."""


class JobDescriptionError(ValueError):
    """Raised when a job description cannot be used; the message is safe to show a user."""


@dataclass(frozen=True, slots=True)
class DraftSkill:
    """A catalogue skill the assistant found in a résumé."""

    skill: Skill
    level: int
    evidence: str


@dataclass(frozen=True, slots=True)
class ProfileDraft:
    """Values read from a résumé, offered to the user to review before saving."""

    name: str
    years_experience: int | None
    skills: tuple[DraftSkill, ...]


@dataclass(frozen=True, slots=True)
class GoalDraft:
    """A goal read from a job description, offered to the user to review before saving."""

    goal_type: GoalType
    goal_description: str
    suggestions: tuple["Suggestion", ...]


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


def create_profile(session: Session, data: ProfileCreate) -> Profile:
    """Store a new profile, with any skills submitted alongside it."""
    for skill in data.skill_levels:
        _get_skill(session, skill.skill_id)
    profile = Profile.model_validate(data)
    session.add(profile)
    session.flush()
    for skill in data.skill_levels:
        entry = ProfileSkill(profile_id=profile.id, skill_id=skill.skill_id, level=skill.level)
        session.merge(entry)
    session.commit()
    session.refresh(profile)
    return profile


def draft_profile_from_resume(
    session: Session, advisor: Advisor, pdf: bytes | None, text: str
) -> ProfileDraft:
    """Ask the advisor to read a résumé and return values for the create form.

    Nothing is stored. Raises `ResumeError` when the résumé cannot be used
    and `AdvisorError` when the advisor fails.
    """
    text = text.strip()
    if pdf is None and not text:
        raise ResumeError("Choose a PDF or paste your résumé as text.")
    if pdf is not None and not pdf.startswith(PDF_SIGNATURE):
        raise ResumeError("That file is not a PDF. Upload a PDF or paste the text instead.")
    if pdf is not None and len(pdf) > MAX_RESUME_BYTES:
        raise ResumeError("That PDF is larger than 5 MB. Paste the text instead.")
    if len(text) > MAX_RESUME_CHARACTERS:
        raise ResumeError("That text is longer than 50,000 characters. Paste a shorter version.")

    skills = {skill.id: skill for skill in session.exec(select(Skill).order_by(Skill.name))}
    names = {skill.id: skill.name for skill in skills.values()}
    answer = advisor.read_resume(ResumeRequest(pdf, text, _catalogue(skills.values(), names)))
    # Keyed by skill id, so a skill the advisor repeats is kept once. Levels and years
    # outside the form's limits are pulled back inside them.
    found = {
        entry.skill_id: DraftSkill(
            skill=skills[entry.skill_id],
            level=min(max(entry.level, MIN_LEVEL), MAX_LEVEL),
            evidence=entry.evidence,
        )
        for entry in answer.skills
        if entry.skill_id in skills
    }
    years = min(answer.years_experience, MAX_YEARS_EXPERIENCE)
    return ProfileDraft(
        name=answer.name.strip()[:MAX_NAME_LENGTH],
        years_experience=years if years > 0 else None,
        skills=tuple(sorted(found.values(), key=lambda entry: entry.skill.name)),
    )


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


def set_goal(session: Session, profile_id: int, data: GoalSet) -> None:
    """Create or replace a profile's goal, adding any goal skills submitted with it."""
    profile = get_profile(session, profile_id)
    _merge_goal_skills(session, profile, data.skill_ids)
    session.merge(
        Goal(
            profile_id=profile.id,
            goal_type=data.goal_type,
            goal_description=data.goal_description,
        )
    )
    session.commit()


def draft_goal_from_job(
    session: Session, profile: Profile, advisor: Advisor, text: str
) -> GoalDraft:
    """Ask the advisor to turn a job description into a goal for the user to review.

    Nothing is stored. Raises `JobDescriptionError` when the text cannot be
    used and `AdvisorError` when the advisor fails.
    """
    text = text.strip()
    if not text:
        raise JobDescriptionError("Paste the job description first.")
    if len(text) > MAX_JOB_CHARACTERS:
        raise JobDescriptionError(
            "That text is longer than 50,000 characters. Paste a shorter version."
        )

    skills = {skill.id: skill for skill in session.exec(select(Skill).order_by(Skill.name))}
    names = {skill.id: skill.name for skill in skills.values()}
    request = JobRequest(text, _known_skills(profile), _catalogue(skills.values(), names))
    answer = advisor.read_job_description(request)
    description = answer.goal_description.strip()[:MAX_GOAL_LENGTH]
    if not description:
        raise JobDescriptionError("The assistant could not find a job in that text.")
    # Keyed by skill id, so a skill the advisor repeats is kept once.
    usable = {
        pick.skill_id: Suggestion(skill=skills[pick.skill_id], reason=pick.reason)
        for pick in answer.skills
        if pick.skill_id in skills
    }
    return GoalDraft(GoalType.ROLE, description, tuple(usable.values()))


def add_goal_skills(session: Session, profile_id: int, data: GoalSkillsAdd) -> None:
    """Add skills to a profile's goal, together with their prerequisites from the graph."""
    profile = get_profile(session, profile_id)
    _merge_goal_skills(session, profile, data.skill_ids)
    session.commit()


def _merge_goal_skills(session: Session, profile: Profile, skill_ids: Sequence[int]) -> None:
    """Put skills and the skills they build on into the profile's goal, without committing."""
    parents = _parent_ids(session)
    for picked_id in skill_ids:
        skill = _get_skill(session, picked_id)
        for skill_id in (skill.id, *prerequisite_ids(skill.id, parents)):
            session.merge(GoalSkill(profile_id=profile.id, skill_id=skill_id))


def suggest_goal_skills(session: Session, profile: Profile, advisor: Advisor) -> GoalSuggestions:
    """Ask the advisor which skills the profile's goal needs.

    Only skills not yet in the goal are offered to the advisor, and anything
    it returns that is not among them is dropped. Raises `NotFoundError` when
    the profile has no goal yet and `AdvisorError` when the advisor fails.
    """
    if profile.goal is None:
        raise NotFoundError(f"Profile {profile.id} has no goal yet.")
    candidates = {skill.id: skill for skill in list_available_goal_skills(session, profile)}
    request = GoalSkillsRequest(
        goal_type=profile.goal.goal_type.value,
        goal_description=profile.goal.goal_description,
        years_experience=profile.years_experience,
        known_skills=_known_skills(profile),
        goal_skills=[entry.skill.name for entry in profile.goal_skills],
        catalogue=_catalogue(candidates.values(), _skill_names(session)),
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
        missing,
        known_ids,
        _parent_ids(session),
        _stack_tiers(session),
        profile.hours_per_week,
        ai_hours={estimate.skill_id: estimate.hours for estimate in profile.hour_estimates},
        logged_minutes=_logged_minutes(profile),
    )


def estimate_path_hours(session: Session, profile: Profile, advisor: Advisor) -> None:
    """Ask the advisor for study hours for each step of the path and store them.

    Estimates for skills outside the path are ignored and hours are kept
    within sensible bounds. Raises `AdvisorError` when the advisor fails, in
    which case the stored estimates are left as they were.
    """
    path = get_learning_path(session, profile)
    request = HoursRequest(
        goal_description=profile.goal.goal_description if profile.goal else "",
        years_experience=profile.years_experience,
        known_skills=_known_skills(profile),
        steps=[
            StepBrief(
                skill_id=step.skill.id,
                name=step.skill.name,
                builds_on=step.builds_on.name if step.builds_on else None,
                default_hours=step.hours,
            )
            for step in path.steps
        ],
    )
    answer = advisor.estimate_hours(request)
    step_ids = {step.skill.id for step in path.steps}
    for estimate in answer.estimates:
        if estimate.skill_id in step_ids:
            session.merge(
                HourEstimate(
                    profile_id=profile.id,
                    skill_id=estimate.skill_id,
                    hours=min(max(estimate.hours, MIN_STEP_HOURS), MAX_STEP_HOURS),
                    reason=estimate.reason,
                )
            )
    session.commit()


def clear_hour_estimates(session: Session, profile_id: int) -> None:
    """Forget the advisor's hours, so the path goes back to distance-based hours."""
    profile = get_profile(session, profile_id)
    for estimate in profile.hour_estimates:
        session.delete(estimate)
    session.commit()


def _logged_minutes(profile: Profile) -> Counter[int]:
    """Add up the profile's logged study time per skill."""
    logged: Counter[int] = Counter()
    for study_session in profile.study_sessions:
        logged[study_session.skill_id] += study_session.minutes
    return logged


def _known_skills(profile: Profile) -> list[str]:
    """Describe the profile's skills for the advisor."""
    return [f"{entry.skill.name} (level {entry.level})" for entry in profile.skills]


def _skill_names(session: Session) -> dict[int, str]:
    """Return every skill's name by id."""
    return dict(session.exec(select(Skill.id, Skill.name)).all())


def _catalogue(skills: Collection[Skill], names: dict[int, str]) -> list[CatalogueEntry]:
    """Describe skills for the advisor; `names` gives each parent's name."""
    return [CatalogueEntry(skill.id, skill.name, names.get(skill.parent_id)) for skill in skills]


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


def complete_step(session: Session, profile_id: int, skill_id: int) -> None:
    """Finish a step: record when, and put the skill on the profile at `COMPLETED_LEVEL`."""
    profile = get_profile(session, profile_id)
    path = get_learning_path(session, profile)
    if skill_id not in {step.skill.id for step in path.steps}:
        raise NotFoundError(f"Skill {skill_id} is not a step on profile {profile_id}'s path.")
    session.merge(
        TrackedStep(profile_id=profile.id, skill_id=skill_id, completed_at=datetime.now(UTC))
    )
    session.merge(ProfileSkill(profile_id=profile.id, skill_id=skill_id, level=COMPLETED_LEVEL))
    session.commit()


def log_study_time(session: Session, profile_id: int, skill_id: int, data: StudyTimeLog) -> None:
    """Record time studied for a step that is still on the profile's path."""
    profile = get_profile(session, profile_id)
    path = get_learning_path(session, profile)
    if skill_id not in {step.skill.id for step in path.steps}:
        raise NotFoundError(f"Skill {skill_id} is not a step on profile {profile_id}'s path.")
    session.add(
        StudySession(
            profile_id=profile.id,
            skill_id=skill_id,
            minutes=data.minutes,
            logged_at=datetime.now(UTC),
        )
    )
    session.commit()


def remove_study_session(session: Session, profile_id: int, session_id: int) -> None:
    """Delete one logged study session, for example one entered by mistake."""
    study_session = session.get(StudySession, session_id)
    if study_session is None or study_session.profile_id != profile_id:
        raise NotFoundError(f"Profile {profile_id} has no study session {session_id}.")
    session.delete(study_session)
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
