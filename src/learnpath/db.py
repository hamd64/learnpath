"""Database engine and session handling."""

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import Engine
from sqlmodel import Session, SQLModel, create_engine

from learnpath import models  # noqa: F401  (importing registers the tables)


def make_engine(database_url: str) -> Engine:
    """Create an engine for the given SQLite URL."""
    return create_engine(database_url, connect_args={"check_same_thread": False})


def create_tables(engine: Engine) -> None:
    """Create any tables that do not exist yet; existing data is left alone."""
    SQLModel.metadata.create_all(engine)


def get_session(request: Request) -> Iterator[Session]:
    """Yield a session scoped to a single request."""
    with Session(request.app.state.engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]
