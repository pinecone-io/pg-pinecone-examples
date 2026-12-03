import pytest
from fastapi.testclient import TestClient

from app import db
from app.compare import compare, short_departments
from app.web import app

pytestmark = pytest.mark.usefixtures("live_db")


@pytest.fixture(scope="module")
def results():
    return compare()


def test_pinecone_fills_every_department_with_ten_rows(results):
    assert [r.department for r in results if r.count >= 10 and r.pinecone_rows != 10] == []


def test_pinecone_matches_exact_search_at_least_as_well_as_pgvector(results):
    assert sum(r.pinecone_recall for r in results) >= sum(r.pgvector_recall for r in results)


def test_pgvector_comes_back_short_in_at_least_one_department(results):
    assert short_departments(results, "pgvector")


def test_search_page_returns_a_full_pinecone_page():
    client = TestClient(app)
    assert "Search the Met" in client.get("/").text
    response = client.get("/api/search", params={"q": "blue ceramic horse", "department": "Arms and Armor"})
    assert response.status_code == 200
    columns = response.json()
    assert len(columns["pinecone"]) == 10
    assert len(columns["pgvector"]) <= 10
    assert {hit["department"] for hit in columns["pinecone"]} == {"Arms and Armor"}


def test_pinecone_container_has_no_hnsw_index_left():
    with db.connect("pinecone") as conn:
        rows = conn.execute("SELECT indexname FROM pg_indexes WHERE tablename = %s", (db.TABLE,))
        names = [row[0] for row in rows]
    assert db.HNSW_INDEX not in names
