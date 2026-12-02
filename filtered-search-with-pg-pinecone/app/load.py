import argparse
import contextlib
import csv
import fcntl
import hashlib
import random
import time
from collections import defaultdict
from pathlib import Path
from typing import Iterator, NamedTuple

import numpy as np

from app import db
from app.embed import MODEL_ID, document_text, embed_texts
from data.fetch import verified_csv
from data.fetch_images import verified_image_csv

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
SEED = 7


class MetObject(NamedTuple):
    object_id: int
    department: str
    title: str
    document: str


@contextlib.contextmanager
def timed(phase: str) -> Iterator[None]:
    start = time.perf_counter()
    yield
    print(f"TIME phase={phase} seconds={time.perf_counter() - start:.1f}", flush=True)


def object_from_row(row: dict[str, str]) -> MetObject:
    document = document_text(
        row["Title"], row["Object Name"], row["Culture"], row["Medium"], row["Artist Display Name"], row["Tags"]
    )
    return MetObject(int(row["Object ID"]), row["Department"].strip(), row["Title"].strip(), document)


def read_objects(path: Path) -> list[MetObject]:
    with path.open(newline="", encoding="utf-8-sig") as handle:
        return [object_from_row(row) for row in csv.DictReader(handle) if row["Department"].strip()]


def sample_by_department(objects: list[MetObject], size: int, seed: int) -> list[MetObject]:
    if size >= len(objects):
        return list(objects)
    groups: dict[str, list[MetObject]] = defaultdict(list)
    for obj in objects:
        groups[obj.department].append(obj)
    rng = random.Random(seed)
    picked: list[MetObject] = []
    for department in sorted(groups):
        members = groups[department]
        picked.extend(rng.sample(members, round(len(members) * size / len(objects))))
    return sorted(picked, key=lambda obj: obj.object_id)


def embeddings_cache_path(objects: list[MetObject]) -> Path:
    digest = hashlib.sha256(MODEL_ID.encode())
    for obj in objects:
        digest.update(f"{obj.object_id}\t{obj.document}\n".encode())
    return DATA_DIR / f"embeddings-{len(objects)}-{digest.hexdigest()[:16]}.npy"


def embeddings_for(objects: list[MetObject]) -> np.ndarray:
    path = embeddings_cache_path(objects)
    if path.exists():
        print(f"EMBED cached={path.name}", flush=True)
        return np.load(path)
    start = time.perf_counter()
    vectors = embed_texts([obj.document for obj in objects], progress=True)
    seconds = time.perf_counter() - start
    print(f"EMBED rows={len(objects)} seconds={seconds:.1f} per_second={len(objects) / seconds:.0f}", flush=True)
    np.save(path, vectors)
    return vectors


def write_objects(name: str, objects: list[MetObject], vectors: np.ndarray) -> None:
    with db.connect(name) as conn:
        db.run_statements(conn, db.SCHEMA_STATEMENTS)
        columns = f"object_id, {db.FILTER_COLUMN}, title, document, {db.VECTOR_COLUMN}"
        with conn.cursor().copy(f"COPY {db.TABLE} ({columns}) FROM STDIN WITH (FORMAT BINARY)") as copy:
            copy.set_types(["int4", "text", "text", "text", "vector"])
            for obj, vector in zip(objects, vectors):
                copy.write_row((*obj, vector))
        conn.execute(f"ANALYZE {db.TABLE}")


def build_hnsw(name: str) -> None:
    with db.connect(name) as conn:
        conn.execute(db.CREATE_HNSW)


def switch_pinecone() -> None:
    with db.connect("pinecone") as conn:
        db.switch_to_pinecone(conn)


@contextlib.contextmanager
def only_load_running() -> Iterator[None]:
    with (DATA_DIR / ".load.lock").open("w") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another app.load is already running; wait for it to finish.") from None
        yield


def load_collection(size: int | None = None, seed: int = SEED) -> list[MetObject]:
    with only_load_running():
        return load_into_both(size, seed)


def load_into_both(size: int | None, seed: int) -> list[MetObject]:
    with timed("read_and_sample"):
        verified_image_csv()
        objects = read_objects(verified_csv())
        if size is not None:
            objects = sample_by_department(objects, size, seed)
    print(f"LOAD rows={len(objects)} departments={len({obj.department for obj in objects})}", flush=True)
    with timed("embed"):
        vectors = embeddings_for(objects)
    for name in db.DATABASES:
        with timed(f"copy_{name}"):
            write_objects(name, objects, vectors)
        with timed(f"hnsw_{name}"):
            build_hnsw(name)
    with timed("switch_pinecone"):
        switch_pinecone()
    return objects


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Load Met objects into both databases.")
    parser.add_argument("--size", type=int, default=None, help="load a seeded sample of this many objects")
    parser.add_argument("--seed", type=int, default=SEED)
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = parse_args()
    with timed("total"):
        load_collection(args.size, args.seed)
