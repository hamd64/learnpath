"""Jinja2 template setup."""

from fastapi.templating import Jinja2Templates

from learnpath.config import PACKAGE_DIR

templates = Jinja2Templates(directory=PACKAGE_DIR / "templates")
