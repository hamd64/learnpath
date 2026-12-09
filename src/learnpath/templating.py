"""Jinja2 template setup."""

from fastapi.templating import Jinja2Templates

from learnpath.config import PACKAGE_DIR
from learnpath.models import Distance, GoalType
from learnpath.schemas import COMPLETED_LEVEL, MAX_LEVEL, MIN_LEVEL

LEVEL_NAMES = {1: "Beginner", 2: "Basic", 3: "Intermediate", 4: "Advanced", 5: "Expert"}
DISTANCE_NAMES = {
    Distance.CLOSE: "Close to what you know",
    Distance.MEDIUM: "Related to what you know",
    Distance.FAR: "New area for you",
}
GOAL_EXAMPLES = {
    GoalType.ROLE: "Become a backend engineer who can design and run APIs in production.",
    GoalType.PROJECT: "Build and launch a mobile app for booking fitness classes.",
    GoalType.STACK: "Move from PHP to TypeScript with Node.js and React.",
}

templates = Jinja2Templates(directory=PACKAGE_DIR / "templates")
templates.env.globals["levels"] = range(MIN_LEVEL, MAX_LEVEL + 1)
templates.env.globals["level_names"] = LEVEL_NAMES
templates.env.globals["distance_names"] = DISTANCE_NAMES
templates.env.globals["goal_examples"] = GOAL_EXAMPLES
templates.env.globals["completed_level"] = COMPLETED_LEVEL
