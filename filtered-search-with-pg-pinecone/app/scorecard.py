import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import NamedTuple

from app import db
from app.compare import QUERIES
from app.embed import embed_query
from app.methods import METHODS, recall_with_ties
from app.search import EXACT_SETTINGS, LIMIT, department_counts, search_with_settings

SCORECARD_PATH = Path(__file__).resolve().parent.parent / "data" / "scorecard.json"
WORKS_RECALL = 0.9
TIE = 1e-9


class Outcome(NamedTuple):
    department: str
    query: str
    method: str
    rows: int
    recall: float
    milliseconds: float
    expected_rows: int


def works(outcome: Outcome) -> bool:
    return outcome.rows >= outcome.expected_rows and outcome.recall >= WORKS_RECALL


def run_department(conns: dict, department: str, count: int, queries: dict) -> list[Outcome]:
    outcomes = []
    for text, vector in queries.items():
        exact = search_with_settings(conns["pgvector"], vector, department, EXACT_SETTINGS)
        for method in METHODS:
            timed = (
                exact
                if method.settings == EXACT_SETTINGS
                else search_with_settings(conns[method.engine], vector, department, method.settings)
            )
            score = recall_with_ties(timed.hits, exact.hits)
            outcomes.append(
                Outcome(department, text, method.key, len(timed.hits), score, timed.milliseconds, min(LIMIT, count))
            )
    return outcomes


def run_all(queries: tuple[str, ...] = QUERIES) -> list[Outcome]:
    vectors = {text: embed_query(text) for text in queries}
    conns = {name: db.connect(name) for name in db.DATABASES}
    try:
        counts = department_counts(conns["pgvector"])
        return [outcome for dept, count in counts.items() for outcome in run_department(conns, dept, count, vectors)]
    finally:
        for conn in conns.values():
            conn.close()


def method_summary(outcomes: list[Outcome]) -> dict:
    times = sorted(outcome.milliseconds for outcome in outcomes)
    return {
        "searches": len(outcomes),
        "works_share": round(sum(map(works, outcomes)) / len(outcomes), 3),
        "full_page_share": round(sum(o.rows >= o.expected_rows for o in outcomes) / len(outcomes), 3),
        "mean_recall": round(statistics.mean(o.recall for o in outcomes), 3),
        "median_ms": round(statistics.median(times), 1),
        "p95_ms": round(times[max(0, int(0.95 * len(times)) - 1)], 1),
    }


def against_pinecone(outcomes: list[Outcome], method: str) -> dict:
    pinecone = {(o.department, o.query): o.recall for o in outcomes if o.method == "pinecone"}
    tally = {"better": 0, "tie": 0, "worse": 0}
    for outcome in (o for o in outcomes if o.method == method):
        difference = outcome.recall - pinecone[(outcome.department, outcome.query)]
        tally["better" if difference > TIE else "worse" if difference < -TIE else "tie"] += 1
    return tally


def summarize(outcomes: list[Outcome]) -> dict:
    by_method, by_department = defaultdict(list), defaultdict(lambda: defaultdict(list))
    for outcome in outcomes:
        by_method[outcome.method].append(outcome)
        by_department[outcome.department][outcome.method].append(outcome)
    return {
        "works_definition": f"a full page and at least {WORKS_RECALL:.0%} of the true top {LIMIT}",
        "queries": len({o.query for o in outcomes}),
        "departments": len(by_department),
        "methods": [{"key": m.key, "label": m.label, **method_summary(by_method[m.key])} for m in METHODS],
        "against_pinecone": {m.key: against_pinecone(outcomes, m.key) for m in METHODS if m.key != "pinecone"},
        "by_department": {
            dept: {key: round(sum(map(works, rows)) / len(rows), 2) for key, rows in methods.items()}
            for dept, methods in sorted(by_department.items())
        },
    }


def main() -> dict:
    scorecard = summarize(run_all())
    SCORECARD_PATH.write_text(json.dumps(scorecard, indent=2) + "\n", encoding="utf-8")
    for method in scorecard["methods"]:
        print(
            f"RESULT scorecard method={method['key']} works={method['works_share']:.0%} "
            f"mean_recall={method['mean_recall']:.3f} median_ms={method['median_ms']}"
        )
    return scorecard


if __name__ == "__main__":
    main()
