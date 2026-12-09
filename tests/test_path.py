"""Tests for the pure learning path functions."""

import pytest

from learnpath.models import Distance, Skill
from learnpath.path import HOURS_BY_DISTANCE, build_path, distance_to_known

JAVASCRIPT = Skill(id=1, name="JavaScript", parent_id=None)
NODE = Skill(id=2, name="Node.js", parent_id=1)
EXPRESS = Skill(id=3, name="Express.js", parent_id=2)
NEXT = Skill(id=4, name="Next.js", parent_id=2)
PYTHON = Skill(id=5, name="Python", parent_id=None)
DJANGO = Skill(id=6, name="Django", parent_id=5)
GO = Skill(id=7, name="Golang", parent_id=None)
TYPESCRIPT = Skill(id=8, name="TypeScript", parent_id=1)

SKILLS = (JAVASCRIPT, NODE, EXPRESS, NEXT, PYTHON, DJANGO, GO, TYPESCRIPT)
PARENTS = {skill.id: skill.parent_id for skill in SKILLS}
STACK_TIERS = {
    (PYTHON.id, TYPESCRIPT.id): Distance.CLOSE,
    (PYTHON.id, GO.id): Distance.MEDIUM,
    (GO.id, JAVASCRIPT.id): Distance.FAR,
}


def step_names(missing: list[Skill]) -> list[str]:
    path = build_path(missing, set(), PARENTS, {}, hours_per_week=10)
    return [step.skill.name for step in path.steps]


@pytest.mark.parametrize(
    ("skill", "known", "expected"),
    [
        (NODE, [JAVASCRIPT], Distance.CLOSE),  # known parent
        (JAVASCRIPT, [NODE], Distance.CLOSE),  # known child
        (EXPRESS, [NEXT], Distance.CLOSE),  # known sibling
        (EXPRESS, [JAVASCRIPT], Distance.CLOSE),  # known grandparent
        (EXPRESS, [TYPESCRIPT], Distance.MEDIUM),  # same tree, further away
        (DJANGO, [JAVASCRIPT], Distance.FAR),  # unrelated
        (DJANGO, [], Distance.FAR),  # nothing known
    ],
)
def test_distance_from_the_skill_graph(
    skill: Skill, known: list[Skill], expected: Distance
) -> None:
    known_ids = {known_skill.id for known_skill in known}

    assert distance_to_known(skill.id, known_ids, PARENTS, {}) == expected


@pytest.mark.parametrize(
    ("skill", "known", "expected"),
    [
        (TYPESCRIPT, [PYTHON], Distance.CLOSE),  # listed under the home stack
        (PYTHON, [TYPESCRIPT], Distance.CLOSE),  # the table is read in both directions
        (GO, [PYTHON], Distance.MEDIUM),
        (GO, [DJANGO], Distance.MEDIUM),  # a framework counts as its stack
        (GO, [JAVASCRIPT], Distance.FAR),
        (GO, [JAVASCRIPT, PYTHON], Distance.MEDIUM),  # the nearest known skill wins
    ],
)
def test_distance_from_the_stack_tiers(
    skill: Skill, known: list[Skill], expected: Distance
) -> None:
    known_ids = {known_skill.id for known_skill in known}

    assert distance_to_known(skill.id, known_ids, PARENTS, STACK_TIERS) == expected


def test_no_missing_skills_gives_an_empty_path() -> None:
    path = build_path([], set(), PARENTS, {}, hours_per_week=10)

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
    path = build_path([EXPRESS, JAVASCRIPT, PYTHON], set(), PARENTS, {}, hours_per_week=10)

    assert [(step.position, step.skill, step.builds_on) for step in path.steps] == [
        (1, JAVASCRIPT, None),
        (2, EXPRESS, JAVASCRIPT),
        (3, PYTHON, None),
    ]


def test_hours_depend_on_distance_and_earlier_steps_count_as_known() -> None:
    path = build_path([JAVASCRIPT, NODE, GO], {PYTHON.id}, PARENTS, STACK_TIERS, hours_per_week=10)

    assert [(step.skill, step.distance, step.hours) for step in path.steps] == [
        (GO, Distance.MEDIUM, 20),  # medium from Python in the tiers table
        (JAVASCRIPT, Distance.FAR, 30),  # nothing related is known
        (NODE, Distance.CLOSE, 10),  # builds on JavaScript, learned one step earlier
    ]
    assert path.total_hours == 60


@pytest.mark.parametrize(
    ("hours_per_week", "weeks", "total_weeks"),
    [
        (30, [(1, 1), (2, 2), (2, 2)], 2),
        (10, [(1, 3), (4, 4), (5, 5)], 5),
        (6, [(1, 5), (6, 7), (7, 9)], 9),
        (60, [(1, 1), (1, 1), (1, 1)], 1),
    ],
)
def test_schedule_follows_the_weekly_pace(
    hours_per_week: int, weeks: list[tuple[int, int]], total_weeks: int
) -> None:
    # JavaScript is far (30 hours); Node.js and Express.js are then close (10 hours each).
    path = build_path([JAVASCRIPT, NODE, EXPRESS], set(), PARENTS, {}, hours_per_week)

    assert [(step.start_week, step.end_week) for step in path.steps] == weeks
    assert path.total_weeks == total_weeks
    assert (
        path.total_hours == HOURS_BY_DISTANCE[Distance.FAR] + 2 * HOURS_BY_DISTANCE[Distance.CLOSE]
    )


def test_ai_hours_replace_the_distance_based_hours() -> None:
    path = build_path(
        [JAVASCRIPT, NODE], set(), PARENTS, {}, hours_per_week=10, ai_hours={NODE.id: 45}
    )

    assert [(step.skill, step.hours, step.ai_estimated) for step in path.steps] == [
        (JAVASCRIPT, 30, False),
        (NODE, 45, True),
    ]
    assert path.total_weeks == 8


@pytest.mark.parametrize(
    ("minutes", "percent", "minutes_left", "weeks"),
    [
        (0, 0, 1800, (1, 3)),
        (20, 1, 1780, (1, 3)),
        (600, 33, 1200, (1, 2)),
        (1800, 100, 0, (1, 1)),
        (2400, 100, 0, (1, 1)),  # logging more than the estimate never goes negative
    ],
)
def test_logged_time_shortens_the_schedule(
    minutes: int, percent: int, minutes_left: int, weeks: tuple[int, int]
) -> None:
    # JavaScript is 30 hours at 10 hours per week; Node.js follows with 10 hours.
    path = build_path(
        [JAVASCRIPT, NODE], set(), PARENTS, {}, hours_per_week=10, logged_minutes={1: minutes}
    )
    javascript, node = path.steps

    assert javascript.minutes_logged == minutes
    assert javascript.percent_logged == percent
    assert javascript.minutes_left == minutes_left
    assert (javascript.start_week, javascript.end_week) == weeks
    assert javascript.hours == 30
    assert node.minutes_logged == 0
    assert node.end_week == path.total_weeks == (minutes_left + 600 + 599) // 600
