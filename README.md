# LearnPath

Hackathon entry built with FastAPI and SQLModel.

## Setup

```sh
uv venv
uv pip install -e ".[dev]"
```

## Run

```sh
.venv/bin/uvicorn --factory learnpath.main:create_app --reload
```

The app is served at <http://127.0.0.1:8000>, with interactive API docs at `/docs`.

## Checks

```sh
.venv/bin/ruff check .
.venv/bin/ruff format --check .
.venv/bin/pytest
```

## Layout

- `src/learnpath/` — application package
- `src/learnpath/templates/` — Jinja2 templates
- `src/learnpath/data/` — seed data (`skills.json`)
- `tests/` — pytest suite
- `.worklog/` — decision log
