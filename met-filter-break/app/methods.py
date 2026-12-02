from typing import NamedTuple

import numpy as np

from app import db
from app.search import EXACT_SETTINGS, Hit, search_with_settings


class Method(NamedTuple):
    key: str
    label: str
    engine: str
    settings: tuple[str, ...]
    cost: str


METHODS = (
    Method("hnsw", "pgvector HNSW, default settings", "pgvector", (), "Fast, but filters after the search."),
    Method(
        "hnsw_ef200",
        "pgvector HNSW, ef_search = 200",
        "pgvector",
        ("SET LOCAL hnsw.ef_search = 200",),
        "Grabs 200 candidates instead of 40: slower, still short on small departments.",
    ),
    Method(
        "iterative",
        "pgvector HNSW, iterative scan",
        "pgvector",
        ("SET LOCAL hnsw.iterative_scan = relaxed_order",),
        "Keeps scanning until enough rows pass the filter, up to hnsw.max_scan_tuples.",
    ),
    Method(
        "exact",
        "Exact search, no index",
        "pgvector",
        EXACT_SETTINGS,
        "Always right; reads every row in the department.",
    ),
    Method("pinecone", "pg_pinecone", "pinecone", (), "Applies the filter during the search."),
)


class MethodResult(NamedTuple):
    key: str
    label: str
    cost: str
    hits: list[Hit]
    milliseconds: float
    recall: float


TIE_TOLERANCE = 1e-6


def recall_with_ties(found: list[Hit], truth: list[Hit]) -> float:
    if not truth:
        return 1.0
    cutoff = max(hit.distance for hit in truth) + TIE_TOLERANCE
    correct = sum(hit.distance <= cutoff for hit in found)
    return min(correct, len(truth)) / len(truth)


def compare_methods(query: np.ndarray, department: str) -> list[MethodResult]:
    conns = {name: db.connect(name) for name in db.DATABASES}
    try:
        exact = search_with_settings(conns["pgvector"], query, department, EXACT_SETTINGS)
        results = []
        for method in METHODS:
            timed = (
                exact
                if method.settings == EXACT_SETTINGS
                else search_with_settings(conns[method.engine], query, department, method.settings)
            )
            score = recall_with_ties(timed.hits, exact.hits)
            results.append(MethodResult(method.key, method.label, method.cost, timed.hits, timed.milliseconds, score))
        return results
    finally:
        for conn in conns.values():
            conn.close()
