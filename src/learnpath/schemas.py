"""Pydantic models for data that arrives from outside: forms and JSON files."""

from typing import Annotated

from fastapi import UploadFile
from pydantic import BaseModel, ConfigDict, Field, field_validator

from learnpath.models import Distance, ProfileBase

MIN_LEVEL = 1
MAX_LEVEL = 5

Level = Annotated[int, Field(ge=MIN_LEVEL, le=MAX_LEVEL)]


class SkillLevelUpdate(BaseModel):
    """The "change level" form."""

    level: Level


class SkillAdd(SkillLevelUpdate):
    """The "add skill" form."""

    skill_id: int


class ProfileCreate(ProfileBase):
    """The "create profile" form, optionally with skills read from a résumé."""

    model_config = ConfigDict(str_strip_whitespace=True)

    skill_levels: list[SkillAdd] = Field(default_factory=list)

    @field_validator("skill_levels", mode="before")
    @classmethod
    def _parse_skill_levels(cls, value: object) -> object:
        """Turn the form's `"<skill id>:<level>"` choices into skills; blank means "skip"."""
        if not isinstance(value, list):
            return value
        keys = ("skill_id", "level")
        return [dict(zip(keys, item.split(":", 1), strict=False)) for item in value if item]


class ResumeUpload(BaseModel):
    """The "read my résumé" form: a PDF, pasted text, or both."""

    file: UploadFile | None = None
    text: str = ""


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
