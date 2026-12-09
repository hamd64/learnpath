# LearnPath

FastAPI + SQLModel app, `src` layout, package `learnpath`. Decisions are logged in `.worklog/README.md`.

## Commands

```sh
uv pip install -e ".[dev]"
.venv/bin/uvicorn --factory learnpath.main:create_app --reload
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pytest
```

## Rules

- Python 3.11+ style, type hints on every function.
- Pydantic models for anything from outside: forms, LLM output, JSON files.
- Endpoints stay thin and call a service function.
- Gap and path logic are pure functions: no database, no network.
- Only one module talks to the LLM.
- Run ruff and pytest before every commit.
- Never put secrets in code, logs or tests.
