import psycopg
import pytest

from app import db

NOT_READY = "databases are not running or not loaded; run the AGENTS.md Run step first"


@pytest.fixture(scope="session")
def live_db() -> None:
    try:
        for name in db.DATABASES:
            with db.connect(name) as conn:
                conn.execute(f"SELECT 1 FROM {db.TABLE} LIMIT 1")
    except (psycopg.OperationalError, psycopg.errors.UndefinedTable) as error:
        pytest.skip(f"{NOT_READY}: {error}")
