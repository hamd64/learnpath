"""Shared pytest fixtures."""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session, SQLModel, create_engine
from sqlmodel.pool import StaticPool

from learnpath.db import get_session
from learnpath.main import create_app


@pytest.fixture
def session() -> Iterator[Session]:
    """Provide a session bound to a fresh in-memory database."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        yield session


@pytest.fixture
def client(session: Session) -> TestClient:
    """Provide a test client whose requests use the in-memory session."""
    app = create_app()
    app.dependency_overrides[get_session] = lambda: session
    return TestClient(app)
