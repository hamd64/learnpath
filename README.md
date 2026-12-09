# LearnPath

Hackathon entry built with FastAPI and SQLModel.

## Setup

```sh
uv venv
uv pip install -e ".[dev]"
```

## Run

```sh
.venv/bin/learnpath
```

The app is served at <http://127.0.0.1:8000>, with interactive API docs at `/docs`.

Profiles are stored in `learnpath.db` (SQLite) in the directory you start the server from,
so they survive a restart. Set `LEARNPATH_DATABASE_URL` to use a different file.

## Checks

```sh
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest
```

## Layout

- `src/learnpath/` — application package
  - `models.py` — database tables
  - `schemas.py` — Pydantic models for forms and JSON files
  - `services.py` — business logic called by the endpoints
  - `gap.py`, `path.py`, `progress.py` — gap analysis, learning path and progress check as pure functions
  - `routes.py` — HTML endpoints
- `src/learnpath/templates/` — Jinja2 templates
- `src/learnpath/data/` — seed data (`skills.json`, `stack_tiers.json`)
- `tests/` — pytest suite
- `.worklog/` — decision log
