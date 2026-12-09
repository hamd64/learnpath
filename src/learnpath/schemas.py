"""Pydantic models for data that arrives from outside: forms and JSON files."""

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field

from learnpath.models import Distance, ProfileBase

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


class GoalSkillsAdd(BaseModel):
    """The "add goal skills" form: one pick from the dropdown or several ticked suggestions."""

    skill_ids: list[int] = []


class SkillRecord(BaseModel):
    """One entry in `skills.json`."""

    id: int
    name: str
    parent_id: int | None = None


class StackTierRecord(BaseModel):
    """One row of `stack_tiers.json`: the stacks at each distance from a home stack."""

    home: str
    close: list[str]
    medium: list[str]
    far: list[str]

    def by_distance(self) -> dict[Distance, list[str]]:
        """Return the row's stacks grouped by distance."""
        return {Distance.CLOSE: self.close, Distance.MEDIUM: self.medium, Distance.FAR: self.far}
