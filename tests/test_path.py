"""Tests for the pure learning path functions."""

import pytest

from learnpath.models import Skill
from learnpath.path import HOURS_PER_SKILL, build_path

JAVASCRIPT = Skill(id=1, name="JavaScript", parent_id=None)
NODE = Skill(id=2, name="Node.js", parent_id=1)
EXPRESS = Skill(id=3, name="Express.js", parent_id=2)
NEXT = Skill(id=4, name="Next.js", parent_id=2)
PYTHON = Skill(id=5, name="Python", parent_id=None)
DJANGO = Skill(id=6, name="Django", parent_id=5)

PARENTS = {skill.id: skill.parent_id for skill in (JAVASCRIPT, NODE, EXPRESS, NEXT, PYTHON, DJANGO)}


def step_names(missing: list[Skill]) -> list[str]:
    return [step.skill.name for step in build_path(missing, PARENTS, hours_per_week=10).steps]


def test_no_missing_skills_gives_an_empty_path() -> None:
    path = build_path([], PARENTS, hours_per_week=10)

    assert path.steps == ()
    assert path.total_hours == 0
    assert path.total_weeks == 0


def test_prerequisites_come_first_whatever_the_input_order() -> None:
    assert step_names([EXPRESS, NODE, JAVASCRIPT]) == ["JavaScript", "Node.js", "Express.js"]


def test_related_skills_stay_together() -> None:
    assert step_names([PYTHON, NEXT, DJANGO, JAVASCRIPT, NODE, EXPRESS]) == [
        "JavaScript",
        "Node.js",
        "Express.js",
        "Next.js",
        "Python",
        "Django",
    ]


def test_order_holds_when_a_skill_in_between_is_not_missing() -> None:
    assert step_names([EXPRESS, JAVASCRIPT]) == ["JavaScript", "Express.js"]


def test_steps_say_what_they_build_on() -> None:
    path = build_path([EXPRESS, JAVASCRIPT, PYTHON], PARENTS, hours_per_week=10)

    assert [(step.position, step.skill, step.builds_on) for step in path.steps] == [
        (1, JAVASCRIPT, None),
        (2, EXPRESS, JAVASCRIPT),
        (3, PYTHON, None),
    ]


@pytest.mark.parametrize(
    ("hours_per_week", "weeks", "total_weeks"),
    [
        (20, [(1, 1), (2, 2), (3, 3)], 3),
        (10, [(1, 2), (3, 4), (5, 6)], 6),
        (6, [(1, 4), (4, 7), (7, 10)], 10),
        (40, [(1, 1), (1, 1), (2, 2)], 2),
    ],
)
def test_schedule_follows_the_weekly_pace(
    hours_per_week: int, weeks: list[tuple[int, int]], total_weeks: int
) -> None:
    path = build_path([JAVASCRIPT, NODE, EXPRESS], PARENTS, hours_per_week)

    assert [(step.start_week, step.end_week) for step in path.steps] == weeks
    assert path.total_weeks == total_weeks
    assert path.total_hours == 3 * HOURS_PER_SKILL


def test_hours_per_skill_can_be_overridden() -> None:
    path = build_path([PYTHON], PARENTS, hours_per_week=5, hours_per_skill=12)

    assert path.total_hours == 12
    assert path.total_weeks == 3
