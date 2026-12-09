"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from learnpath import services
from learnpath.config import PACKAGE_DIR, Settings, get_settings
from learnpath.db import create_tables, make_engine
from learnpath.routes import router
from learnpath.templating import templates

SKILLS_FILE = "skills.json"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Open the database and load the skill catalogue for the app's lifetime."""
    settings: Settings = app.state.settings
    engine = make_engine(settings.database_url)
    create_tables(engine)
    with Session(engine) as session:
        services.seed_skills(session, services.load_skill_records(settings.data_dir / SKILLS_FILE))
    app.state.engine = engine
    yield
    engine.dispose()


def not_found(request: Request, exc: services.NotFoundError) -> HTMLResponse:
    """Render a 404 page for a missing profile or skill."""
    return _error_page(request, status.HTTP_404_NOT_FOUND, "Not found", [str(exc)])


def invalid_input(request: Request, exc: RequestValidationError) -> HTMLResponse:
    """Render a 422 page listing what was wrong with a submitted form."""
    messages = [f"{error['loc'][-1]}: {error['msg']}" for error in exc.errors()]
    return _error_page(request, status.HTTP_422_UNPROCESSABLE_CONTENT, "Invalid input", messages)


def _error_page(
    request: Request, status_code: int, title: str, messages: list[str]
) -> HTMLResponse:
    context = {"title": title, "messages": messages}
    return templates.TemplateResponse(request, "error.html", context, status_code=status_code)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Build and configure the application."""
    app = FastAPI(title="LearnPath", lifespan=lifespan)
    app.state.settings = settings or get_settings()
    app.add_exception_handler(services.NotFoundError, not_found)
    app.add_exception_handler(RequestValidationError, invalid_input)
    app.include_router(router)
    app.mount("/static", StaticFiles(directory=PACKAGE_DIR / "static"), name="static")
    return app


app = create_app()
