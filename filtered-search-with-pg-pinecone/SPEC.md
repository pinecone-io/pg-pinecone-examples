# Spec: search the Met, watch the filter break, switch to pg_pinecone

Reader: a developer who searches with pgvector and adds a `WHERE` filter, or is about to.

## What it is

A small web page that searches the Metropolitan Museum of Art's open-access collection by description ("armor for a child", "tea bowl") with a department dropdown. It shows two result columns side by side: pgvector with its HNSW index, and pg_pinecone. Both run the same SQL:

```sql
SELECT ... FROM objects WHERE department = $1 ORDER BY embedding <=> $2 LIMIT 10;
```

With "All departments" both columns return 10 rows. Pick a department and the pgvector column comes back with fewer than 10 rows, or none, because HNSW finds nearby rows first and filters afterwards. The pg_pinecone column stays full.

## The switch

Two Postgres containers in `compose.yaml` hold the same data:

- `pgvector`: image `pgvector/pgvector:0.8.7-pg17`, with `CREATE INDEX ... USING hnsw (embedding vector_cosine_ops)`.
- `pinecone`: image `pineconeteam/pg_pinecone:0.13.0-pg17` with `shared_preload_libraries=pg_pinecone`, loaded the same way, then switched with `SWITCH_STATEMENTS` in `app/db.py`: `CREATE EXTENSION pg_pinecone`, `pinecone.create_index('objects', 'embedding', filter_column => 'department')`, and `DROP INDEX` of the HNSW index.

Both containers build with `maintenance_work_mem=2GB`, `max_parallel_maintenance_workers=7` and `shm_size: 3g`.

## Main result

`uv run python -m app.compare` runs 20 fixed queries in every department on both containers, plus an exact search (`SET LOCAL enable_indexscan = off`) as the truth. It prints the index each query used, one averaged line per department, and a summary:

```text
RESULT department=<name> share=<pct> pgvector_rows=<0..10> pinecone_rows=<0..10> pgvector_recall=<0..1> pinecone_recall=<0..1>
RESULT departments_where_pgvector_short=<n>/<N>
RESULT engine=<pgvector|pinecone> short_searches=<n>/<N> mean_recall=<0..1>
```

Measured on the full collection: pgvector short in about 350 of 380 filtered searches, mean recall about 0.10; pg_pinecone short in 0 of 380, mean recall about 0.95. HNSW builds vary, so reruns differ slightly.

`uv run python -m app.scorecard` runs the same 380 searches five ways and saves `data/scorecard.json` for the page. A search works when it returns a full page with at least 9 of the exact top 10: HNSW default 7%, `ef_search` 200 17%, iterative scan 50%, pg_pinecone 93%, exact 100%.

## Claims

1. `app/search.py` sends the same SQL to both databases; only the connection string differs.
2. `app/db.py` holds every pg_pinecone statement.
3. `app/compare.py` reports rows returned and recall against exact search for every department on both engines, averaged over 20 queries.
4. `verify.py` starts the stack from clean, loads the full collection, and fails unless pg_pinecone returns 10 rows in every department that has at least 10 objects and pgvector comes back short in at least one.
5. `app/methods.py` runs one search five ways and scores recall against exact search, counting ties at the cutoff distance as correct.
6. `app/scorecard.py` saves how often each method works, overall and per department, to `data/scorecard.json`.

pg_pinecone module: `app/db.py`

## Swap points

| Swap point | Where | Value |
|---|---|---|
| Table | `app/db.py:11` | `objects` |
| Vector column | `app/db.py:12` | `embedding` |
| Filter column | `app/db.py:13` | `department` |
| Text embedded | `app/embed.py:13`, `app/embed.py:17` | documents as `passage: {Title}. {Object Name}. {Culture}. {Medium}. {Artist Display Name}. {Tags}.`; queries as `query: {query}` |
| Embedding model | `app/embed.py:7` | `intfloat/e5-base-v2` through `sentence-transformers`, 768 dimensions |
| Dataset | `data/fetch.py:6` | `data/fetch.py` |
| Rows loaded | `app/load.py:122` | every object; `--size N` loads a seeded sample that keeps each department's share |

## Datasets

| Name | Source URL | License | Size | Modality | Fetch |
|---|---|---|---|---|---|
| Met Museum open access metadata | https://github.com/metmuseum/openaccess | CC0 | `MetObjects.csv`, 341,146,858 bytes | text | `data/fetch.py` downloads commit `edaffe3e7c98210368be25e6e6be89c1e0776e37` and checks sha256 `e1983a5e63065f0fbb247798132a0be7ec9bc304f62f84af6ddb3bd66e10962f` |
| Met Museum open access metadata with image links (openaccess.csv.gz) | https://huggingface.co/datasets/metmuseum/openaccess | CC0 | `openaccess.csv.gz`, about 25 MB | text (image URLs only) | `data/fetch_images.py` downloads revision `c65f8d6041aea7b3bc767a54d93772c3c6a365f6` and checks sha256 `ea654951c5adbef3f73f2f73f58af8aa9c2954eea49dd1dca811362205003914`; thumbnails load from the Met's site in the reader's browser |

Primary key: `Object ID` (integer). Filter: `Department`. The CSV holds text only. Rows with no `Department` are dropped, leaving 503,480 objects in 19 departments. The CSV and the embeddings are cached in `data/`.

Measured on an Apple M4 Pro: embedding 503,480 objects took 922.6 s (546 per second). HNSW built in about 30 s; pg_pinecone's index in about 20 s. Index sizes: about 1.5 GB and 67 MB.

Below roughly 300,000 to 500,000 rows the planner scans instead of using pg_pinecone's index for filtered queries, so `--size` samples do not show the difference.

## Stack

Python with FastAPI, `sentence-transformers` and `torch`, managed with `uv`. One HTML page, no front-end build. Postgres 17 in Docker.

## Final step with a free Pinecone key

`SELECT pinecone.set_engine('objects', 'remote');` on the `pinecone` container moves search to Pinecone; the page and filter keep working. Tested only on a 20,000-row sample (`app.load --size 20000`): the full collection would use most of a free Starter plan.
