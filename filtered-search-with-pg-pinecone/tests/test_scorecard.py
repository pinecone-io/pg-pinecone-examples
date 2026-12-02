from app.scorecard import Outcome, against_pinecone, method_summary, works


def outcome(method: str, rows: int, recall: float, query: str = "q", department: str = "D") -> Outcome:
    return Outcome(department, query, method, rows, recall, 10.0, 10)


def test_works_needs_a_full_page_and_nine_of_the_true_ten():
    assert works(outcome("x", 10, 0.9))
    assert not works(outcome("x", 10, 0.8))
    assert not works(outcome("x", 9, 1.0))


def test_method_summary_reports_shares_of_working_and_full_pages():
    summary = method_summary([outcome("x", 10, 1.0), outcome("x", 10, 0.5), outcome("x", 3, 0.3), outcome("x", 0, 0.0)])
    assert summary["works_share"] == 0.25
    assert summary["full_page_share"] == 0.5
    assert summary["mean_recall"] == 0.45


def test_against_pinecone_counts_better_tied_and_worse_searches():
    outcomes = [
        outcome("pinecone", 10, 0.9, "a"),
        outcome("iterative", 10, 1.0, "a"),
        outcome("pinecone", 10, 1.0, "b"),
        outcome("iterative", 10, 1.0, "b"),
        outcome("pinecone", 10, 1.0, "c"),
        outcome("iterative", 10, 0.4, "c"),
    ]
    assert against_pinecone(outcomes, "iterative") == {"better": 1, "tie": 1, "worse": 1}
