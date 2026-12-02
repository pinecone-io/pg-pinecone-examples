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

Tests in `tests/test_live.py` need the stack from Run.

## Verify

```bash
uv run python verify.py
```

Starts the stack from clean, loads the full collection, checks that pg_pinecone returns 10 rows in every department with at least 10 objects and that pgvector comes back short in at least one, then tears down. Exits 0 or 1.

## Teardown

```bash
docker compose down -v
```

## Maintain

- Check the app still works: run Verify. Read the `PLAN` lines from `app.compare` to see which index each query used.
- New pg_pinecone version: change the image tag in `compose.yaml` (the only place in code and config), pin the matching `pgvector/pgvector` tag, run Verify, and update the measured numbers in `README.md`.
- The switch statements live in `SWITCH_STATEMENTS` in `app/db.py`; the README copies them, so update both together.
