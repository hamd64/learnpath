"""FastAPI application factory."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates

from learnpath.config import PACKAGE_DIR
from learnpath.db import create_db_and_tables

templates = Jinja2Templates(directory=PACKAGE_DIR / "templates")


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Prepare the database before the app starts serving requests."""
    create_db_and_tables()
    yield


def create_app() -> FastAPI:
    """Build and configure the application."""
    app = FastAPI(title="LearnPath", lifespan=lifespan)

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request) -> HTMLResponse:
        """Render the landing page."""
        return templates.TemplateResponse(request, "index.html")

    return app
