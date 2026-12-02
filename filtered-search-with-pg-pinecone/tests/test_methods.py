import gzip

import psycopg
import pytest

from app.embed import embed_query
from app.methods import compare_methods, recall_with_ties
from app.search import Hit
from data.fetch_images import read_image_links


def hit(object_id: int, distance: float) -> Hit:
    return Hit(object_id, "", "", distance)


def test_recall_counts_a_tie_at_the_cutoff_as_correct():
    truth = [hit(1, 0.1), hit(2, 0.2)]
    assert recall_with_ties([hit(1, 0.1), hit(9, 0.2)], truth) == 1.0
    assert recall_with_ties([hit(1, 0.1), hit(9, 0.3)], truth) == 0.5


def test_read_image_links_keeps_objects_that_have_an_image(tmp_path):
    path = tmp_path / "links.csv.gz"
    with gzip.open(path, "wt", encoding="utf-8") as handle:
        handle.write("objectID,primaryImageSmall\n1,https://images.example/1.jpg\n2,\n")
    assert read_image_links(path) == {1: "https://images.example/1.jpg"}


@pytest.fixture(scope="module")
def methods():
    try:
        results = compare_methods(embed_query("paintings"), "Islamic Art")
    except psycopg.OperationalError as error:
        pytest.fail(f"databases are not running or not loaded; run the AGENTS.md Run step first: {error}")
    return {result.key: result for result in results}


def test_exact_search_is_the_reference_with_full_recall(methods):
    assert methods["exact"].recall == 1.0
    assert len(methods["exact"].hits) == 10


def test_pinecone_returns_a_full_page_while_default_hnsw_comes_back_short(methods):
    assert len(methods["pinecone"].hits) == 10
    assert len(methods["hnsw"].hits) < 10


def test_iterative_scan_recovers_at_least_as_many_rows_as_default_hnsw(methods):
    assert len(methods["iterative"].hits) >= len(methods["hnsw"].hits)
