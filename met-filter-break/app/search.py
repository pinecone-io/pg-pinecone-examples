import time
from typing import NamedTuple

import numpy as np
import psycopg

from app.db import FILTER_COLUMN, TABLE, VECTOR_COLUMN

LIMIT = 10
ALL_DEPARTMENTS = ""

SELECT = f"SELECT object_id, title, {FILTER_COLUMN}, {VECTOR_COLUMN} <=> %(query)s AS distance, document FROM {TABLE}"
ORDER = f" ORDER BY {VECTOR_COLUMN} <=> %(query)s LIMIT %(limit)s"
FILTERED_SQL = SELECT + f" WHERE {FILTER_COLUMN} = %(department)s" + ORDER
UNFILTERED_SQL = SELECT + ORDER


class Hit(NamedTuple):
    object_id: int
    title: str
    department: str
    distance: float
    document: str = ""


def search_sql(department: str) -> str:
    return FILTERED_SQL if department else UNFILTERED_SQL


def search(conn: psycopg.Connection, query: np.ndarray, department: str, limit: int = LIMIT) -> list[Hit]:
    params = {"query": query, "department": department, "limit": limit}
    return [Hit(*row) for row in conn.execute(search_sql(department), params).fetchall()]


def plan_index_names(plan: dict) -> list[str]:
    names = [plan["Index Name"]] if "Index Name" in plan else []
    for child in plan.get("Plans", []):
        names.extend(plan_index_names(child))
    return names


def search_plan(conn: psycopg.Connection, query: np.ndarray, department: str, limit: int = LIMIT) -> str:
    params = {"query": query, "department": department, "limit": limit}
    plan = conn.execute("EXPLAIN (FORMAT JSON) " + search_sql(department), params).fetchone()[0][0]["Plan"]
    return ",".join(plan_index_names(plan)) or "seqscan"


EXACT_SETTINGS = ("SET LOCAL enable_indexscan = off",)


class TimedHits(NamedTuple):
    hits: list[Hit]
    milliseconds: float


def search_with_settings(
    conn: psycopg.Connection, query: np.ndarray, department: str, settings: tuple[str, ...]
) -> TimedHits:
    with conn.transaction():
        for setting in settings:
            conn.execute(setting)
        started = time.perf_counter()
        hits = search(conn, query, department)
        return TimedHits(hits, (time.perf_counter() - started) * 1000)


def exact_search(conn: psycopg.Connection, query: np.ndarray, department: str, limit: int = LIMIT) -> list[Hit]:
    with conn.transaction():
        for setting in EXACT_SETTINGS:
            conn.execute(setting)
        return search(conn, query, department, limit)


def department_counts(conn: psycopg.Connection) -> dict[str, int]:
    sql = f"SELECT {FILTER_COLUMN}, count(*) FROM {TABLE} GROUP BY 1 ORDER BY 1"
    return dict(conn.execute(sql).fetchall())
