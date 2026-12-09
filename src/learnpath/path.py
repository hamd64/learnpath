"""Learning path: pure functions over the skill graph, no database and no network."""

import math
from collections import defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping
from dataclasses import dataclass

from learnpath.gap import prerequisite_ids
from learnpath.models import Distance, Skill

HOURS_BY_DISTANCE = {Distance.CLOSE: 10, Distance.MEDIUM: 20, Distance.FAR: 30}

MINUTES_PER_HOUR = 60

# A parent, a child or a sibling in the skill graph is at most this many links away.
CLOSE_LINKS = 2

# The stack tiers table as `{(home skill id, other skill id): distance}`.
StackTiers = Mapping[tuple[int, int], Distance]


@dataclass(frozen=True, slots=True)
class PathStep:
    """One skill to learn, with where it falls in the schedule."""

    position: int
    skill: Skill
    builds_on: Skill | None
    distance: Distance
    hours: int
    ai_estimated: bool
    minutes_logged: int
    start_week: int
    end_week: int

    @property
    def minutes_left(self) -> int:
        """Study time still to do, never below zero."""
        return max(self.hours * MINUTES_PER_HOUR - self.minutes_logged, 0)

    @property
    def percent_logged(self) -> int:
        """How much of the step's estimate has been logged, capped at 100."""
        return min(100, round(100 * self.minutes_logged / (self.hours * MINUTES_PER_HOUR)))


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


def distance_to_known(
    skill_id: int,
    known_ids: Collection[int],
    parents: Mapping[int, int | None],
    stack_tiers: StackTiers,
) -> Distance:
    """Rate how far a skill is from the nearest skill the learner knows.

    Two sources are combined and the nearest rating wins. In the skill
    graph, a known parent, child or sibling is close and anything else
    known in the same tree is medium. In the stack tiers table, the rating
    is looked up between the two skills' stacks, in either direction. With
    nothing related known, the skill is far.
    """
    lineage = [skill_id, *prerequisite_ids(skill_id, parents)]
    ratings = [
        rating
        for known_id in known_ids
        for rating in _ratings(
            lineage, [known_id, *prerequisite_ids(known_id, parents)], stack_tiers
        )
    ]
    return min(ratings, key=list(Distance).index, default=Distance.FAR)


def _ratings(
    lineage: list[int], known_lineage: list[int], stack_tiers: StackTiers
) -> Iterator[Distance]:
    """Yield every rating the graph and the tiers table give for one known skill."""
    for up, ancestor in enumerate(lineage):
        for down, known_ancestor in enumerate(known_lineage):
            if ancestor == known_ancestor:
                yield Distance.CLOSE if up + down <= CLOSE_LINKS else Distance.MEDIUM
            for pair in ((known_ancestor, ancestor), (ancestor, known_ancestor)):
                if pair in stack_tiers:
                    yield stack_tiers[pair]


def build_path(
    missing: Iterable[Skill],
    known_ids: Collection[int],
    parents: Mapping[int, int | None],
    stack_tiers: StackTiers,
    hours_per_week: int,
    ai_hours: Mapping[int, int] | None = None,
    logged_minutes: Mapping[int, int] | None = None,
) -> LearningPath:
    """Order the missing skills and schedule them at `hours_per_week`.

    `parents` is the whole skill graph as `{skill id: parent id}`. A skill
    always comes after the missing skills it builds on, and a chain of
    related skills stays together. Each step's hours depend on how far the
    skill is from what the learner knows by then, earlier steps included;
    see `distance_to_known`. `ai_hours` maps skill ids to hours estimated by
    the assistant, which replace the distance-based hours for those skills.
    `logged_minutes` maps skill ids to study time already logged; the weeks
    are planned from what is left of each step.
    """
    steps: list[PathStep] = []
    ai_hours = ai_hours or {}
    logged_minutes = logged_minutes or {}
    known = set(known_ids)
    minutes_per_week = hours_per_week * MINUTES_PER_HOUR
    minutes_planned = 0
    for position, (skill, builds_on) in enumerate(_ordered(missing, parents), start=1):
        distance = distance_to_known(skill.id, known, parents, stack_tiers)
        hours = ai_hours.get(skill.id, HOURS_BY_DISTANCE[distance])
        minutes_logged = logged_minutes.get(skill.id, 0)
        minutes_left = max(hours * MINUTES_PER_HOUR - minutes_logged, 0)
        start_week = minutes_planned // minutes_per_week + 1
        end_week = math.ceil((minutes_planned + minutes_left) / minutes_per_week)
        steps.append(
            PathStep(
                position=position,
                skill=skill,
                builds_on=builds_on,
                distance=distance,
                hours=hours,
                ai_estimated=skill.id in ai_hours,
                minutes_logged=minutes_logged,
                start_week=start_week,
                # A step with nothing left still occupies the week it falls in.
                end_week=max(start_week, end_week),
            )
        )
        known.add(skill.id)
        minutes_planned += minutes_left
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
