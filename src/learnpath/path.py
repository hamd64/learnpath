"""Learning path: pure functions over the skill graph, no database and no network."""

import math
from collections import defaultdict
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass

from learnpath.gap import prerequisite_ids
from learnpath.models import Skill

HOURS_PER_SKILL = 20


@dataclass(frozen=True, slots=True)
class PathStep:
    """One skill to learn, with where it falls in the schedule."""

    position: int
    skill: Skill
    builds_on: Skill | None
    hours: int
    start_week: int
    end_week: int


@dataclass(frozen=True, slots=True)
class LearningPath:
    """The ordered steps that close a profile's gap."""

    steps: tuple[PathStep, ...]
    hours_per_week: int

    @property
    def total_hours(self) -> int:
        """Study hours needed for every step."""
        return sum(step.hours for step in self.steps)

    @property
    def total_weeks(self) -> int:
        """Weeks the path takes at the learner's weekly pace."""
        return self.steps[-1].end_week if self.steps else 0


def build_path(
    missing: Iterable[Skill],
    parents: Mapping[int, int | None],
    hours_per_week: int,
    hours_per_skill: int = HOURS_PER_SKILL,
) -> LearningPath:
    """Order the missing skills and schedule them at `hours_per_week`.

    `parents` is the whole skill graph as `{skill id: parent id}`. A skill
    always comes after the missing skills it builds on, and a chain of
    related skills stays together.
    """
    steps: list[PathStep] = []
    hours_done = 0
    for position, (skill, builds_on) in enumerate(_ordered(missing, parents), start=1):
        steps.append(
            PathStep(
                position=position,
                skill=skill,
                builds_on=builds_on,
                hours=hours_per_skill,
                start_week=hours_done // hours_per_week + 1,
                end_week=math.ceil((hours_done + hours_per_skill) / hours_per_week),
            )
        )
        hours_done += hours_per_skill
    return LearningPath(steps=tuple(steps), hours_per_week=hours_per_week)


def _ordered(
    missing: Iterable[Skill], parents: Mapping[int, int | None]
) -> Iterator[tuple[Skill, Skill | None]]:
    """Yield each skill after the missing skill it builds on, paired with that skill."""
    by_id = {skill.id: skill for skill in sorted(missing, key=lambda skill: skill.name)}
    starting_points: list[Skill] = []
    followers: defaultdict[int, list[Skill]] = defaultdict(list)
    for skill in by_id.values():
        # The nearest prerequisite that is also missing; closer ones may be known already.
        anchor = next((i for i in prerequisite_ids(skill.id, parents) if i in by_id), None)
        if anchor is None:
            starting_points.append(skill)
        else:
            followers[anchor].append(skill)

    def walk(skill: Skill, builds_on: Skill | None) -> Iterator[tuple[Skill, Skill | None]]:
        yield skill, builds_on
        for follower in followers[skill.id]:
            yield from walk(follower, skill)

    for skill in starting_points:
        yield from walk(skill, None)
