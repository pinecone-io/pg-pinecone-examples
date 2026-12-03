# Agent guide

Read `SPEC.md` first. Every pg_pinecone statement lives in `app/db.py`.

## Setup

```bash
uv sync
uv run python -m data.fetch
```

## Run

```bash
docker compose up -d --wait
uv run python -m app.load
uv run python -m app.compare
uv run python -m app.scorecard
```

## Test

```bash
uv run ruff check .
uv run pytest
```

Tests that need the databases (`tests/test_live.py` and the live tests in `tests/test_methods.py`) skip unless the stack from Run is up and loaded.

## Verify

```bash
uv run python verify.py
```

Starts the stack from clean, loads the full collection, checks that pg_pinecone uses its index and returns 10 rows in every department with at least 10 objects, and that pgvector comes back short in at least one, then tears down. Exits 0 or 1.

## Teardown

```bash
docker compose down -v
```

## Maintain

- Check the app still works: run Verify. Read the `PLAN` lines from `app.compare` to see which index each query used.
- New pg_pinecone version: change the image tag in `compose.yaml` and in the diff under "The switch" in `README.md`, pin the matching `pgvector/pgvector` tag in both, run Verify, and update the measured numbers in `README.md`.
- The switch statements live in `SWITCH_STATEMENTS` in `app/db.py`; the README copies them, so update both together.
