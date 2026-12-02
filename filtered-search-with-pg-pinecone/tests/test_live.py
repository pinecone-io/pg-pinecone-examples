import psycopg
import pytest
from fastapi.testclient import TestClient

from app import db
from app.compare import compare
from app.web import app


@pytest.fixture(scope="module")
def results():
    try:
        return compare()
    except psycopg.OperationalError as error:
        pytest.fail(f"databases are not running or not loaded; run the AGENTS.md Run step first: {error}")


def test_pinecone_fills_every_department_with_ten_rows(results):
    assert [r.department for r in results if r.count >= 10 and r.pinecone_rows != 10] == []


def test_pinecone_matches_exact_search_at_least_as_well_as_pgvector(results):
    assert sum(r.pinecone_recall for r in results) >= sum(r.pgvector_recall for r in results)


def test_search_page_shows_pgvector_short_and_pinecone_full():
    client = TestClient(app)
    assert "Search the Met" in client.get("/").text
    response = client.get("/api/search", params={"q": "blue ceramic horse", "department": "Arms and Armor"})
    assert response.status_code == 200
    columns = response.json()
    assert len(columns["pinecone"]) == 10
    assert len(columns["pgvector"]) < 10
    assert {hit["department"] for hit in columns["pinecone"]} == {"Arms and Armor"}


def test_pinecone_container_has_no_hnsw_index_left():
    with db.connect("pinecone") as conn:
        rows = conn.execute("SELECT indexname FROM pg_indexes WHERE tablename = %s", (db.TABLE,))
        names = [row[0] for row in rows]
    assert db.HNSW_INDEX not in names
