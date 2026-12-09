"""Gap analysis: pure functions over the skill graph, no database and no network."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from learnpath.models import Skill


@dataclass(frozen=True, slots=True)
class GapEntry:
    """One skill the goal needs, compared with what the learner already has."""

    skill: Skill
    level: int | None
    needed_for: tuple[Skill, ...]

    @property
    def missing(self) -> bool:
        """Whether the learner does not have this skill yet."""
        return self.level is None


def prerequisite_ids(skill_id: int, parents: Mapping[int, int | None]) -> list[int]:
    """Return the skills that `skill_id` builds on, nearest first.

    In the skill graph a skill's parent is what it builds on, so the
    prerequisites are its chain of ancestors.
    """
    chain: list[int] = []
    parent_id = parents.get(skill_id)
    while parent_id is not None and parent_id != skill_id and parent_id not in chain:
        chain.append(parent_id)
        parent_id = parents.get(parent_id)
    return chain


def analyse_gap(goal_skills: Iterable[Skill], levels: Mapping[int, int]) -> list[GapEntry]:
    """Compare the skills a goal needs with the learner's current levels.

    `levels` maps the id of each skill the learner has to its level. Entries
    come back in the order of `goal_skills`; each one lists the other goal
    skills that build directly on it.
    """
    goal_skills = list(goal_skills)
    return [
        GapEntry(
            skill=skill,
            level=levels.get(skill.id),
            needed_for=tuple(other for other in goal_skills if other.parent_id == skill.id),
        )
        for skill in goal_skills
    ]
