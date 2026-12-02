import os

import psycopg
from pgvector.psycopg import register_vector

DATABASES = {
    "pgvector": os.environ.get("PGVECTOR_URL", "postgresql://postgres:postgres@127.0.0.1:5441/met"),
    "pinecone": os.environ.get("PINECONE_URL", "postgresql://postgres:postgres@127.0.0.1:5442/met"),
}

TABLE = "objects"
VECTOR_COLUMN = "embedding"
FILTER_COLUMN = "department"
HNSW_INDEX = f"{TABLE}_{VECTOR_COLUMN}_hnsw"

SCHEMA_STATEMENTS = [
    "CREATE EXTENSION IF NOT EXISTS vector",
    f"DROP TABLE IF EXISTS {TABLE} CASCADE",
    f"CREATE TABLE {TABLE} (object_id integer PRIMARY KEY, {FILTER_COLUMN} text NOT NULL, title text NOT NULL,"
    f" document text NOT NULL, {VECTOR_COLUMN} vector(768) NOT NULL)",
]

CREATE_HNSW = f"CREATE INDEX {HNSW_INDEX} ON {TABLE} USING hnsw ({VECTOR_COLUMN} vector_cosine_ops)"

SWITCH_STATEMENTS = [
    "CREATE EXTENSION IF NOT EXISTS pg_pinecone",
    f"SELECT pinecone.create_index('{TABLE}', '{VECTOR_COLUMN}', filter_column => '{FILTER_COLUMN}')",
    f"DROP INDEX {HNSW_INDEX}",
]


def connect(name: str) -> psycopg.Connection:
    conn = psycopg.connect(DATABASES[name], autocommit=True)
    conn.execute("CREATE EXTENSION IF NOT EXISTS vector")
    register_vector(conn)
    return conn


def run_statements(conn: psycopg.Connection, statements: list[str]) -> None:
    for statement in statements:
        conn.execute(statement)


def switch_to_pinecone(conn: psycopg.Connection) -> None:
    run_statements(conn, SWITCH_STATEMENTS)
