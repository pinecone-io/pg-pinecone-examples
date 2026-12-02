import functools
import json
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from app import db
from app.embed import DIMENSION, MODEL_ID, document_text, embed_query, query_text
from app.methods import compare_methods
from app.scorecard import SCORECARD_PATH
from app.search import ALL_DEPARTMENTS, LIMIT, Hit, department_counts
from data.fetch_images import PATH as IMAGE_CSV
from data.fetch_images import image_links

PAGE = Path(__file__).resolve().parent / "index.html"
INDEX_SIZES_SQL = (
    "SELECT indexname, pg_relation_size(indexname::regclass) FROM pg_indexes WHERE tablename = %s AND indexname <> %s"
)

app = FastAPI(title="Search the Met")


@functools.cache
def cached_image_links() -> dict[int, str]:
    return image_links() if IMAGE_CSV.exists() else {}


def hit_with_image(hit: Hit) -> dict:
    return {**hit._asdict(), "image": cached_image_links().get(hit.object_id, "")}


def vector_index_megabytes(name: str) -> dict[str, float]:
    with db.connect(name) as conn:
        rows = conn.execute(INDEX_SIZES_SQL, (db.TABLE, f"{db.TABLE}_pkey")).fetchall()
    return {index: round(size / 1_048_576) for index, size in rows}


@app.get("/", response_class=HTMLResponse)
def index_page() -> str:
    return PAGE.read_text()


@app.get("/api/departments")
def departments() -> dict[str, int]:
    with db.connect("pgvector") as conn:
        return department_counts(conn)


@app.get("/api/about")
def about() -> dict:
    with db.connect("pgvector") as conn:
        rows = conn.execute(f"SELECT count(*) FROM {db.TABLE}").fetchone()[0]
        ef_search = conn.execute("SELECT current_setting('hnsw.ef_search', true)").fetchone()[0]
    return {
        "rows": rows,
        "model": MODEL_ID,
        "dimension": DIMENSION,
        "ef_search": int(ef_search or 40),
        "limit": LIMIT,
        "index_megabytes": {name: vector_index_megabytes(name) for name in db.DATABASES},
        "document_template": document_text("{Title}", "{Object Name}", "{Culture}", "{Medium}", "{Artist}", "{Tags}"),
        "query_template": query_text("{your search}"),
        "sql": (
            f"SELECT ... FROM {db.TABLE} WHERE {db.FILTER_COLUMN} = $1 ORDER BY {db.VECTOR_COLUMN} <=> $2 LIMIT {LIMIT}"
        ),
    }


@app.get("/api/scorecard")
def scorecard() -> dict:
    if not SCORECARD_PATH.exists():
        return {"available": False}
    return {"available": True, **json.loads(SCORECARD_PATH.read_text(encoding="utf-8"))}


@app.get("/api/search")
def search_objects(q: str, department: str = ALL_DEPARTMENTS) -> dict:
    results = compare_methods(embed_query(q), department)
    methods = [
        {
            "key": result.key,
            "label": result.label,
            "cost": result.cost,
            "milliseconds": round(result.milliseconds, 1),
            "recall": round(result.recall, 2),
            "hits": [hit_with_image(hit) for hit in result.hits],
        }
        for result in results
    ]
    by_key = {method["key"]: method for method in methods}
    return {"methods": methods, "pgvector": by_key["hnsw"]["hits"], "pinecone": by_key["pinecone"]["hits"]}
