"""Tests for loading and seeding the bundled data files."""

from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlmodel import Session, select

from learnpath.config import Settings
from learnpath.db import create_tables, make_engine
from learnpath.models import Distance, Skill, StackTier
from learnpath.schemas import SkillRecord, StackTierRecord
from learnpath.services import (
    load_skill_records,
    load_stack_tier_records,
    seed_skills,
    seed_stack_tiers,
)


def test_bundled_catalogue_loads() -> None:
    records = load_skill_records(Settings().data_dir / "skills.json")

    assert len(records) == 100
    assert SkillRecord(id=75, name="Python", parent_id=None) in records


def test_malformed_catalogue_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "skills.json"
    path.write_text('[{"id": "not a number", "name": "Python"}]')

    with pytest.raises(ValidationError):
        load_skill_records(path)


def test_seeding_twice_updates_instead_of_duplicating(settings: Settings) -> None:
    engine = make_engine(settings.database_url)
    create_tables(engine)

    with Session(engine) as session:
        seed_skills(session, [SkillRecord(id=1, name="Pyhton")])
        seed_skills(session, [SkillRecord(id=1, name="Python")])

        assert [skill.name for skill in session.exec(select(Skill)).all()] == ["Python"]


def test_bundled_stack_tiers_load() -> None:
    records = load_stack_tier_records(Settings().data_dir / "stack_tiers.json")

    assert len(records) == 16
    python = next(record for record in records if record.home == "Python")
    assert python.by_distance() == {
        Distance.CLOSE: ["TypeScript", "PHP"],
        Distance.MEDIUM: ["Golang", "Kotlin", "Java"],
        Distance.FAR: ["Rust", "Elixir"],
    }


def test_seeding_stack_tiers_skips_stacks_outside_the_catalogue(settings: Settings) -> None:
    engine = make_engine(settings.database_url)
    create_tables(engine)
    tiers = StackTierRecord(home="Python", close=["PHP"], medium=["Golang"], far=["Rust"])
    unknown_home = StackTierRecord(home="Ruby", close=["Python"], medium=[], far=[])

    with Session(engine) as session:
        seed_skills(
            session,
            [
                SkillRecord(id=1, name="Python"),
                SkillRecord(id=2, name="PHP"),
                SkillRecord(id=3, name="Golang"),
            ],
        )
        seed_stack_tiers(session, [tiers, unknown_home])
        seed_stack_tiers(session, [tiers, unknown_home])

        stored = session.exec(select(StackTier).order_by(StackTier.skill_id)).all()

    assert [(tier.home_id, tier.skill_id, tier.distance) for tier in stored] == [
        (1, 2, Distance.CLOSE),
        (1, 3, Distance.MEDIUM),
    ]
