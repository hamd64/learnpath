"""Jinja2 template setup."""

from fastapi.templating import Jinja2Templates

from learnpath.config import PACKAGE_DIR
from learnpath.schemas import MAX_LEVEL, MIN_LEVEL

LEVEL_NAMES = {1: "Beginner", 2: "Basic", 3: "Intermediate", 4: "Advanced", 5: "Expert"}

templates = Jinja2Templates(directory=PACKAGE_DIR / "templates")
templates.env.globals["levels"] = range(MIN_LEVEL, MAX_LEVEL + 1)
templates.env.globals["level_names"] = LEVEL_NAMES
