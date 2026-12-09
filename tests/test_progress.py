"""Tests for the pure progress check function."""

from datetime import datetime

from learnpath.models import Skill
from learnpath.path import LearningPath, build_path
from learnpath.progress import DoneStep, check_progress

JAVASCRIPT = Skill(id=1, name="JavaScript", parent_id=None)
NODE = Skill(id=2, name="Node.js", parent_id=1)
PYTHON = Skill(id=3, name="Python", parent_id=None)
DOCKER = Skill(id=4, name="Docker", parent_id=None)

PARENTS = {skill.id: skill.parent_id for skill in (JAVASCRIPT, NODE, PYTHON, DOCKER)}


def path_of(*missing: Skill) -> LearningPath:
    return build_path(missing, set(), PARENTS, {}, hours_per_week=10)


def done(skill: Skill, day: int = 1) -> DoneStep:
    return DoneStep(skill=skill, completed_at=datetime(2026, 12, day))


def test_first_step_of_the_path_is_next() -> None:
    progress = check_progress(path_of(NODE, JAVASCRIPT, PYTHON), [JAVASCRIPT, NODE, PYTHON], [])

    assert progress.next_step.skill == JAVASCRIPT
    assert [step.skill for step in progress.upcoming] == [NODE, PYTHON]
    assert progress.total_steps == 3
    assert not progress.changed
    assert not progress.finished


def test_done_steps_count_towards_the_total() -> None:
    progress = check_progress(path_of(NODE, PYTHON), [JAVASCRIPT, NODE, PYTHON], [done(JAVASCRIPT)])

    assert [step.skill for step in progress.done] == [JAVASCRIPT]
    assert progress.next_step.skill == NODE
    assert progress.total_steps == 3
    assert not progress.changed


def test_done_steps_are_listed_oldest_first() -> None:
    progress = check_progress(path_of(), [NODE, JAVASCRIPT], [done(NODE, 9), done(JAVASCRIPT, 2)])

    assert [step.skill for step in progress.done] == [JAVASCRIPT, NODE]


def test_finished_when_steps_are_done_and_none_remain() -> None:
    progress = check_progress(path_of(), [PYTHON], [done(PYTHON)])

    assert progress.finished
    assert progress.next_step is None


def test_an_empty_plan_is_not_finished() -> None:
    assert not check_progress(path_of(), [], []).finished


def test_step_outside_the_confirmed_plan_is_added() -> None:
    progress = check_progress(path_of(JAVASCRIPT, DOCKER), [JAVASCRIPT], [])

    assert [step.skill for step in progress.added] == [DOCKER]
    assert progress.dropped == ()
    assert progress.changed


def test_planned_step_that_left_the_path_is_dropped() -> None:
    progress = check_progress(path_of(JAVASCRIPT), [JAVASCRIPT, DOCKER], [])

    assert progress.dropped == (DOCKER,)
    assert progress.added == ()
    assert progress.changed


def test_done_step_is_not_dropped() -> None:
    progress = check_progress(path_of(NODE), [JAVASCRIPT, NODE], [done(JAVASCRIPT)])

    assert progress.dropped == ()
