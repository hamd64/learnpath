"""Tests for the skill catalogue loader and seeding."""

from pathlib import Path

import pytest
from pydantic import ValidationError
from sqlmodel import Session, select

from learnpath.config import Settings
from learnpath.db import create_tables, make_engine
from learnpath.models import Skill
from learnpath.schemas import SkillRecord
from learnpath.services import load_skill_records, seed_skills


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
