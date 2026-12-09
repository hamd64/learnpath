# LearnPath

Hackathon entry built in Python with FastAPI and SQLModel. It stores skill profiles and goals,
analyses the gap between them, plans a learning path, tracks progress, and uses Claude to read
résumés and job descriptions, suggest goal skills and estimate study hours.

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
If port 8000 is busy, start it on another port:

```sh
.venv/bin/uvicorn learnpath.main:app --port 8001
```

Profiles are stored in `learnpath.db` (SQLite) in the directory you start the server from,
so they survive a restart. Set `LEARNPATH_DATABASE_URL` to use a different file.

## Assistant (optional)

Claude can help in four places: reading a résumé to pre-fill a new profile, turning a job
description into a goal, suggesting goal skills on the gap page, and estimating study hours on
the learning path. Copy `.env.example` to
`.env` and set `ANTHROPIC_API_KEY`. Without a key, or when a call fails, the page says so and
the manual way keeps working. A résumé is sent to the assistant but never stored.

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
  - `llm.py` — the only module that talks to the LLM
- `src/learnpath/templates/` — Jinja2 templates
- `src/learnpath/data/` — seed data (`skills.json`, `stack_tiers.json`)
- `tests/` — pytest suite
- `.worklog/` — decision log
