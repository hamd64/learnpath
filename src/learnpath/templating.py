"""Jinja2 template setup."""

from fastapi.templating import Jinja2Templates

from learnpath.config import PACKAGE_DIR
from learnpath.models import Distance
from learnpath.schemas import MAX_LEVEL, MIN_LEVEL

LEVEL_NAMES = {1: "Beginner", 2: "Basic", 3: "Intermediate", 4: "Advanced", 5: "Expert"}
DISTANCE_NAMES = {
    Distance.CLOSE: "Close to what you know",
    Distance.MEDIUM: "Related to what you know",
    Distance.FAR: "New area for you",
}

templates = Jinja2Templates(directory=PACKAGE_DIR / "templates")
templates.env.globals["levels"] = range(MIN_LEVEL, MAX_LEVEL + 1)
templates.env.globals["level_names"] = LEVEL_NAMES
templates.env.globals["distance_names"] = DISTANCE_NAMES
