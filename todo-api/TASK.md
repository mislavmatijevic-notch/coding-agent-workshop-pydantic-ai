# Task: Todo REST API

Build a small REST API for a todo list in this folder, in Python with FastAPI.

## Project

- A uv project in this folder, with its own `pyproject.toml` and Python 3.13. Create it with `uv init --bare --no-workspace --python 3.13` (`--no-workspace`, so it doesn't change the `pyproject.toml` in the folder above).
- uv may warn that `VIRTUAL_ENV` doesn't match the project environment. That's expected: this project uses its own `.venv`. Ignore the warning.
- Add packages with `uv add`, using the latest versions:
  - dependencies: `fastapi`, `uvicorn`
  - dev dependencies (`uv add --dev`): `pytest`, `httpx` (FastAPI's `TestClient` needs it)
- Put the code in `app.py` and the tests in `test_app.py`, both directly in this folder.

## app.py

- Exports the FastAPI app as `app`. Tests use it with `TestClient`, without a real server.
- The todo list is kept in memory. A todo is a Pydantic model: `{ id: int, text: str, done: bool }`.
- Also exports `reset_todos()`, which empties the list and resets the id counter to 1, so tests are independent of each other.

| Route | What it does | Success | Errors |
|---|---|---|---|
| `GET /todos` | returns all todos | 200 | |
| `POST /todos` | body `{ text }`, creates a todo with `done: false` | 201 + the new todo | 400 if `text` is missing or empty (including only whitespace) |
| `PATCH /todos/{id}` | marks the todo as done (`done: true`) | 200 + the todo | 404 if the id doesn't exist |
| `DELETE /todos/{id}` | deletes the todo | 204, no body | 404 if the id doesn't exist |

Errors return JSON in the form `{ "error": "..." }`. That includes FastAPI's own validation errors: they must return 400 with this shape, not FastAPI's default 422.

## test_app.py

Tests with `pytest` and FastAPI's `TestClient` for all routes, including:

- empty, whitespace-only and missing `text` → 400 with an `error` field
- non-existent id for `PATCH` and `DELETE` → 404
- `DELETE` actually removes the todo from the list

Call `reset_todos()` before every test (a pytest fixture with `autouse=True`).

## Done when

1. `uv sync` succeeds.
2. `uv run pytest` succeeds and all tests are green.
3. The server really works: start it in the background on port 3017 (`uv run uvicorn app:app --port 3017`), add one todo with a `curl` POST, check with a `curl` GET that it's in the list, then stop the server.
