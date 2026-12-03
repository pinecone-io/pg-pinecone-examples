import gzip
import hashlib

import pytest

from app.embed import embed_query
from app.methods import compare_methods, recall_with_ties
from app.search import Hit
from data import fetch_images
from data.fetch_images import image_csv_or_none, read_image_links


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


def serve_image_csv(tmp_path, monkeypatch, content: bytes, expected: bytes) -> None:
    source = tmp_path / "source.csv.gz"
    source.write_bytes(content)
    monkeypatch.setattr(fetch_images, "URL", source.as_uri())
    monkeypatch.setattr(fetch_images, "SHA256", hashlib.sha256(expected).hexdigest())


def test_image_download_replaces_a_bad_file(tmp_path, monkeypatch):
    serve_image_csv(tmp_path, monkeypatch, b"good", b"good")
    path = tmp_path / "images.csv.gz"
    path.write_bytes(b"half a downl")
    assert image_csv_or_none(path) == path
    assert path.read_bytes() == b"good"


def test_image_download_failure_leaves_no_file_and_does_not_raise(tmp_path, monkeypatch):
    serve_image_csv(tmp_path, monkeypatch, b"corrupt", b"good")
    path = tmp_path / "images.csv.gz"
    assert image_csv_or_none(path) is None
    assert sorted(p.name for p in tmp_path.iterdir()) == ["source.csv.gz"]


@pytest.fixture(scope="module")
def methods(live_db):
    results = compare_methods(embed_query("paintings"), "Islamic Art")
    return {result.key: result for result in results}


def test_exact_search_is_the_reference_with_full_recall(methods):
    assert methods["exact"].recall == 1.0
    assert len(methods["exact"].hits) == 10


def test_pinecone_returns_a_full_page_and_at_least_as_many_rows_as_default_hnsw(methods):
    assert len(methods["pinecone"].hits) == 10
    assert len(methods["hnsw"].hits) <= len(methods["pinecone"].hits)


def test_iterative_scan_recovers_at_least_as_many_rows_as_default_hnsw(methods):
    assert len(methods["iterative"].hits) >= len(methods["hnsw"].hits)
