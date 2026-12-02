from typing import NamedTuple

import numpy as np
import psycopg

from app import db
from app.embed import embed_query
from app.search import ALL_DEPARTMENTS, LIMIT, Hit, department_counts, exact_search, search, search_plan

QUERIES = (
    "blue ceramic horse",
    "armor for a child",
    "portrait of a woman in a hat",
    "gold coin",
    "woodblock print of a wave",
    "silk evening dress",
    "amulet shaped like a scarab",
    "violin",
    "stained glass window",
    "marble bust of an emperor",
    "tea bowl",
    "landscape at sunset",
    "photograph of a city street",
    "carved wooden mask",
    "illuminated manuscript page",
    "bronze sword",
    "porcelain vase with dragons",
    "lace collar",
    "chess piece",
    "sketch of hands",
)


class DepartmentResult(NamedTuple):
    department: str
    share: float
    count: int
    pgvector_rows: float
    pinecone_rows: float
    pgvector_recall: float
    pinecone_recall: float
    pgvector_plan: str = ""
    pinecone_plan: str = ""


def recall(found: list[Hit], truth: list[Hit]) -> float:
    if not truth:
        return 1.0
    expected = {hit.object_id for hit in truth}
    return len(expected & {hit.object_id for hit in found}) / len(expected)


def result_line(result: DepartmentResult) -> str:
    return (
        f'RESULT department="{result.department}" share={result.share:.2%}'
        f" pgvector_rows={round(result.pgvector_rows, 1):g} pinecone_rows={round(result.pinecone_rows, 1):g}"
        f" pgvector_recall={result.pgvector_recall:.2f} pinecone_recall={result.pinecone_recall:.2f}"
    )


def plan_line(result: DepartmentResult) -> str:
    return f'PLAN department="{result.department}" pgvector={result.pgvector_plan} pinecone={result.pinecone_plan}'


def is_short(result: DepartmentResult, engine: str) -> bool:
    return getattr(result, f"{engine}_rows") < min(LIMIT, result.count)


def short_departments(results: list[DepartmentResult], engine: str) -> list[str]:
    return [result.department for result in results if is_short(result, engine)]


def compare_department(
    conns: dict[str, psycopg.Connection], query: np.ndarray, department: str, count: int, total: int
) -> DepartmentResult:
    truth = exact_search(conns["pgvector"], query, department)
    pgvector_hits = search(conns["pgvector"], query, department)
    pinecone_hits = search(conns["pinecone"], query, department)
    return DepartmentResult(
        department or "All departments",
        count / total,
        count,
        len(pgvector_hits),
        len(pinecone_hits),
        recall(pgvector_hits, truth),
        recall(pinecone_hits, truth),
        search_plan(conns["pgvector"], query, department),
        search_plan(conns["pinecone"], query, department),
    )


def average_results(per_query: list[DepartmentResult]) -> DepartmentResult:
    def mean(field: str) -> float:
        return sum(getattr(result, field) for result in per_query) / len(per_query)

    def plans(field: str) -> str:
        return "+".join(sorted({getattr(result, field) for result in per_query}))

    return per_query[0]._replace(
        pgvector_rows=mean("pgvector_rows"),
        pinecone_rows=mean("pinecone_rows"),
        pgvector_recall=mean("pgvector_recall"),
        pinecone_recall=mean("pinecone_recall"),
        pgvector_plan=plans("pgvector_plan"),
        pinecone_plan=plans("pinecone_plan"),
    )


def compare_per_query(queries: tuple[str, ...] = QUERIES) -> dict[str, list[DepartmentResult]]:
    vectors = [embed_query(text) for text in queries]
    conns = {name: db.connect(name) for name in db.DATABASES}
    try:
        counts = department_counts(conns["pgvector"])
        total = sum(counts.values())
        departments = {ALL_DEPARTMENTS: total, **counts}
        return {
            department: [compare_department(conns, vector, department, count, total) for vector in vectors]
            for department, count in departments.items()
        }
    finally:
        for conn in conns.values():
            conn.close()


def compare(queries: tuple[str, ...] = QUERIES) -> list[DepartmentResult]:
    per_query = compare_per_query(queries)
    return [average_results(results) for department, results in per_query.items() if department != ALL_DEPARTMENTS]


def pgvector_settings() -> str:
    with db.connect("pgvector") as conn:
        rows = conn.execute(f"SELECT count(*) FROM {db.TABLE}").fetchone()[0]
        ef_search = conn.execute("SELECT current_setting('hnsw.ef_search', true)").fetchone()[0]
        iterative = conn.execute("SELECT current_setting('hnsw.iterative_scan', true)").fetchone()[0]
    return f"rows={rows} dimension=768 hnsw.ef_search={ef_search} hnsw.iterative_scan={iterative}"


def summary_lines(per_query: dict[str, list[DepartmentResult]]) -> list[str]:
    pairs = [result for department, results in per_query.items() if department != ALL_DEPARTMENTS for result in results]
    lines = []
    for engine in db.DATABASES:
        short = sum(is_short(result, engine) for result in pairs)
        mean_recall = sum(getattr(result, f"{engine}_recall") for result in pairs) / len(pairs)
        lines.append(f"RESULT engine={engine} short_searches={short}/{len(pairs)} mean_recall={mean_recall:.3f}")
    return lines


def main() -> list[DepartmentResult]:
    per_query = compare_per_query()
    averaged = [average_results(results) for results in per_query.values()]
    print(f"QUERIES {len(QUERIES)} {pgvector_settings()}")
    for result in averaged:
        print(plan_line(result))
    for result in averaged:
        print(result_line(result))
    departments = averaged[1:]
    short = short_departments(departments, "pgvector")
    print(f"RESULT departments_where_pgvector_short={len(short)}/{len(departments)}")
    for line in summary_lines(per_query):
        print(line)
    return departments


if __name__ == "__main__":
    main()
