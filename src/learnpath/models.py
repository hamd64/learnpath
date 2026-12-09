"""Database tables."""

from datetime import datetime
from enum import StrEnum
from typing import Optional

from sqlmodel import Field, Relationship, SQLModel

MAX_NAME_LENGTH = 100
MAX_YEARS_EXPERIENCE = 60
MAX_GOAL_LENGTH = 1000


class GoalType(StrEnum):
    """What kind of goal a profile is working towards."""

    ROLE = "role"
    PROJECT = "project"
    STACK = "stack"


class Distance(StrEnum):
    """How far a skill is from what the learner already knows."""

    CLOSE = "close"
    MEDIUM = "medium"
    FAR = "far"


class Skill(SQLModel, table=True):
    """A skill from the catalogue in `skills.json`."""

    id: int = Field(primary_key=True)
    name: str = Field(index=True)
    parent_id: int | None = Field(default=None, foreign_key="skill.id")


class StackTier(SQLModel, table=True):
    """How far one stack is from a home stack, from the stack tiers table."""

    home_id: int = Field(foreign_key="skill.id", primary_key=True)
    skill_id: int = Field(foreign_key="skill.id", primary_key=True)
    distance: Distance


class ProfileBase(SQLModel):
    """Profile fields shared by the create form and the database table."""

    name: str = Field(min_length=1, max_length=MAX_NAME_LENGTH)
    years_experience: int = Field(ge=0, le=MAX_YEARS_EXPERIENCE)
    hours_per_week: int = Field(ge=1, le=168)


class Profile(ProfileBase, table=True):
    """A learner's profile: who they are and what they know."""

    id: int | None = Field(default=None, primary_key=True)

    goal: Optional["Goal"] = Relationship(back_populates="profile", cascade_delete=True)
    skills: list["ProfileSkill"] = Relationship(back_populates="profile", cascade_delete=True)
    goal_skills: list["GoalSkill"] = Relationship(back_populates="profile", cascade_delete=True)
    tracked_steps: list["TrackedStep"] = Relationship(back_populates="profile", cascade_delete=True)
    hour_estimates: list["HourEstimate"] = Relationship(
        back_populates="profile", cascade_delete=True
    )
    study_sessions: list["StudySession"] = Relationship(
        back_populates="profile", cascade_delete=True
    )


class GoalBase(SQLModel):
    """Goal fields shared by the goal form and the database table."""

    goal_type: GoalType
    goal_description: str = Field(min_length=1, max_length=MAX_GOAL_LENGTH)


class Goal(GoalBase, table=True):
    """What a profile is working towards; a profile has at most one."""

    profile_id: int = Field(foreign_key="profile.id", primary_key=True)

    profile: Profile = Relationship(back_populates="goal")


class ProfileSkill(SQLModel, table=True):
    """A skill on a profile, with the learner's self-assessed level."""

    profile_id: int = Field(foreign_key="profile.id", primary_key=True)
    skill_id: int = Field(foreign_key="skill.id", primary_key=True)
    level: int

    profile: Profile = Relationship(back_populates="skills")
    skill: Skill = Relationship()


class GoalSkill(SQLModel, table=True):
    """A skill the profile's goal needs."""

    profile_id: int = Field(foreign_key="profile.id", primary_key=True)
    skill_id: int = Field(foreign_key="skill.id", primary_key=True)

    profile: Profile = Relationship(back_populates="goal_skills")
    skill: Skill = Relationship()


class TrackedStep(SQLModel, table=True):
    """A learning path step in the plan the learner confirmed, finished or not."""

    profile_id: int = Field(foreign_key="profile.id", primary_key=True)
    skill_id: int = Field(foreign_key="skill.id", primary_key=True)
    completed_at: datetime | None = None

    profile: Profile = Relationship(back_populates="tracked_steps")
    skill: Skill = Relationship()


class HourEstimate(SQLModel, table=True):
    """The assistant's study-hours estimate for one skill on a profile's path."""

    profile_id: int = Field(foreign_key="profile.id", primary_key=True)
    skill_id: int = Field(foreign_key="skill.id", primary_key=True)
    hours: int
    reason: str

    profile: Profile = Relationship(back_populates="hour_estimates")


class StudySession(SQLModel, table=True):
    """Time a learner logged against one skill on their path."""

    id: int | None = Field(default=None, primary_key=True)
    profile_id: int = Field(foreign_key="profile.id", index=True)
    skill_id: int = Field(foreign_key="skill.id")
    minutes: int
    logged_at: datetime

    profile: Profile = Relationship(back_populates="study_sessions")
