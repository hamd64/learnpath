"""Development server: `learnpath` or `python -m learnpath`."""

import uvicorn

from learnpath.config import PACKAGE_DIR

WATCHED_FILES = ["*.py", "*.html", "*.css"]


def main() -> None:
    """Serve the app locally, restarting whenever code, templates or styles change."""
    uvicorn.run(
        "learnpath.main:app",
        reload=True,
        reload_dirs=[str(PACKAGE_DIR)],
        reload_includes=WATCHED_FILES,
    )


if __name__ == "__main__":
    main()
