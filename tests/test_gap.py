"""Tests for the pure gap analysis functions."""

from learnpath.gap import GapEntry, analyse_gap, prerequisite_ids
from learnpath.models import Skill

JAVASCRIPT = Skill(id=1, name="JavaScript", parent_id=None)
NODE = Skill(id=2, name="Node.js", parent_id=1)
EXPRESS = Skill(id=3, name="Express.js", parent_id=2)
PYTHON = Skill(id=4, name="Python", parent_id=None)

PARENTS = {skill.id: skill.parent_id for skill in (JAVASCRIPT, NODE, EXPRESS, PYTHON)}


def test_prerequisites_are_the_ancestors_nearest_first() -> None:
    assert prerequisite_ids(EXPRESS.id, PARENTS) == [NODE.id, JAVASCRIPT.id]


def test_root_skill_has_no_prerequisites() -> None:
    assert prerequisite_ids(PYTHON.id, PARENTS) == []


def test_unknown_skill_has_no_prerequisites() -> None:
    assert prerequisite_ids(999, PARENTS) == []


def test_prerequisites_stop_at_a_cycle() -> None:
    assert prerequisite_ids(1, {1: 2, 2: 3, 3: 1}) == [2, 3]
    assert prerequisite_ids(1, {1: 1}) == []


def test_analyse_gap_marks_skills_without_a_level_as_missing() -> None:
    gap = analyse_gap([JAVASCRIPT, PYTHON], levels={JAVASCRIPT.id: 4})

    assert gap == [
        GapEntry(skill=JAVASCRIPT, level=4, needed_for=()),
        GapEntry(skill=PYTHON, level=None, needed_for=()),
    ]
    assert [entry.missing for entry in gap] == [False, True]


def test_analyse_gap_lists_goal_skills_that_build_on_each_entry() -> None:
    gap = analyse_gap([EXPRESS, JAVASCRIPT, NODE], levels={})

    assert [(entry.skill, entry.needed_for) for entry in gap] == [
        (EXPRESS, ()),
        (JAVASCRIPT, (NODE,)),
        (NODE, (EXPRESS,)),
    ]


def test_analyse_gap_ignores_skills_outside_the_goal() -> None:
    assert analyse_gap([], levels={PYTHON.id: 5}) == []
