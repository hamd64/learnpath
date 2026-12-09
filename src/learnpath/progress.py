"""Progress check: pure functions over a learning path, no database and no network."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime

from learnpath.models import Skill
from learnpath.path import LearningPath, PathStep


@dataclass(frozen=True, slots=True)
class DoneStep:
    """A step the learner has finished."""

    skill: Skill
    completed_at: datetime


@dataclass(frozen=True, slots=True)
class Progress:
    """Where a learner stands on their path, and how the path changed since they confirmed it."""

    path: LearningPath
    done: tuple[DoneStep, ...]
    added: tuple[PathStep, ...]
    dropped: tuple[Skill, ...]

    @property
    def next_step(self) -> PathStep | None:
        """The step to work on now."""
        return self.path.steps[0] if self.path.steps else None

    @property
    def upcoming(self) -> tuple[PathStep, ...]:
        """The steps that follow the next one."""
        return self.path.steps[1:]

    @property
    def total_steps(self) -> int:
        """Finished and remaining steps together."""
        return len(self.done) + len(self.path.steps)

    @property
    def changed(self) -> bool:
        """Whether the path differs from the plan the learner confirmed."""
        return bool(self.added or self.dropped)

    @property
    def finished(self) -> bool:
        """Whether at least one step is done and none remain."""
        return bool(self.done) and not self.path.steps


def check_progress(
    path: LearningPath, planned: Iterable[Skill], done: Iterable[DoneStep]
) -> Progress:
    """Compare the current path with the plan the learner confirmed.

    `path` holds the steps still to learn. `planned` is every skill in the
    confirmed plan, finished or not. Steps in the path that were never
    planned are `added`; planned skills that are neither finished nor in
    the path any more are `dropped`.
    """
    planned = list(planned)
    done = tuple(sorted(done, key=lambda step: step.completed_at))
    planned_ids = {skill.id for skill in planned}
    settled_ids = {step.skill.id for step in path.steps} | {step.skill.id for step in done}
    return Progress(
        path=path,
        done=done,
        added=tuple(step for step in path.steps if step.skill.id not in planned_ids),
        dropped=tuple(skill for skill in planned if skill.id not in settled_ids),
    )
