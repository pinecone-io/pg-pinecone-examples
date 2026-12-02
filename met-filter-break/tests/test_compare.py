from app.compare import DepartmentResult, average_results, recall, result_line, short_departments
from app.search import Hit


def hits(*ids: int) -> list[Hit]:
    return [Hit(object_id, "", "", 0.0) for object_id in ids]


def test_recall_counts_overlap_with_exact_results():
    assert recall(hits(1, 2, 9), hits(1, 2, 3, 4)) == 0.5
    assert recall([], hits(1, 2)) == 0.0


def test_short_departments_ignore_departments_smaller_than_the_limit():
    results = [
        DepartmentResult("Tiny", 0.001, 4, 4, 4, 1.0, 1.0),
        DepartmentResult("Small", 0.01, 500, 3, 10, 0.3, 1.0),
        DepartmentResult("Large", 0.4, 20000, 10, 10, 1.0, 1.0),
    ]
    assert short_departments(results, "pgvector") == ["Small"]
    assert short_departments(results, "pinecone") == []


def test_result_line_reports_rows_and_recall():
    line = result_line(DepartmentResult("Arms and Armor", 0.0274, 1370, 2, 10, 0.2, 1.0))
    assert line == (
        'RESULT department="Arms and Armor" share=2.74% pgvector_rows=2 pinecone_rows=10'
        " pgvector_recall=0.20 pinecone_recall=1.00"
    )


def test_average_results_averages_rows_and_recall_and_lists_every_plan():
    per_query = [
        DepartmentResult("Arms and Armor", 0.03, 1370, 0, 10, 0.0, 1.0, "hnsw", "pinecone_idx"),
        DepartmentResult("Arms and Armor", 0.03, 1370, 3, 10, 0.3, 0.8, "seqscan", "pinecone_idx"),
    ]
    averaged = average_results(per_query)
    assert (averaged.pgvector_rows, averaged.pinecone_rows) == (1.5, 10)
    assert (averaged.pgvector_recall, averaged.pinecone_recall) == (0.15, 0.9)
    assert (averaged.pgvector_plan, averaged.pinecone_plan) == ("hnsw+seqscan", "pinecone_idx")
