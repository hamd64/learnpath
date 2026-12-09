"""Pydantic models for data that arrives from outside: forms and JSON files."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from learnpath.models import ProfileBase

MIN_LEVEL = 1
MAX_LEVEL = 5

Level = Annotated[int, Field(ge=MIN_LEVEL, le=MAX_LEVEL)]


class ProfileCreate(ProfileBase):
    """The "create profile" form."""

    model_config = ConfigDict(str_strip_whitespace=True)


class SkillLevelUpdate(BaseModel):
    """The "change level" form."""

    level: Level


class SkillAdd(SkillLevelUpdate):
    """The "add skill" form."""

    skill_id: int


class GoalSkillAdd(BaseModel):
    """The "add goal skill" form."""

    skill_id: int


class SkillRecord(BaseModel):
    """One entry in `skills.json`."""

    id: int
    name: str
    parent_id: int | None = None
