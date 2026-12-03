# Learn about Filtered Vector Search by Searching for Art

Build an open source, local search engine for the Met's public domain art, while learning how pg_pinecone keeps filtered searches accurate where pgvector misses.

This demo costs nothing to run, and doesn't require any API keys!

![50-second demo](demo.gif)

## Quickstart

You'll need Docker with 8 GB of memory, [uv](https://docs.astral.sh/uv/) and 10 GB of disk.
Embeddings are made locally with [`intfloat/e5-base-v2`](https://huggingface.co/intfloat/e5-base-v2) (768 dimensions), so no embedding API key is needed.

Clone the repo, `cd` into this folder, then:

```bash
docker compose up -d --wait
uv run python -m app.load
uv run uvicorn app.web:app --port 8010
```

The first load downloads about 800 MB, then embeds every object: about 15 minutes on an Apple M4 Pro, cached afterwards.

Then open http://127.0.0.1:8010/?q=illuminated+manuscript&department=The+Libraries.

## What you'll see

This demo is designed to lightly "benchmark" how filtering works with different flavors of pgvector and pg_pinecone. pg_pinecone is completely open source, and it replaces pgvector's index, not pgvector: your `vector` column and SQL stay the same. It indexes vectors in a way that is particularly performant for filtered searches.

Each search runs five ways, with rows, recall and time. A scorecard shows how often each works across 380 searches.

## Results

Measured on 503,480 rows of 768 dimensions, an Apple M4 Pro (Docker: 12 CPUs, 7.7 GB), at pgvector 0.8.7 and pg_pinecone 0.13.0 defaults. Twenty queries ran in each of 19 departments. A search "works" when its full page holds at least 9 of the exact search's top 10.

```text
method                     works   mean recall   median time
pgvector HNSW, default       7%       0.11          1.9 ms
HNSW, ef_search = 200       17%       0.25          3.8 ms
HNSW, iterative scan        50%       0.72         22.6 ms
exact search, no index     100%       1.00         24.5 ms
pg_pinecone                 93%       0.97          8.4 ms
```

pgvector's default HNSW is faster only because it returns almost nothing. Of the methods that return a full, accurate page most of the time, pg_pinecone is the fastest.

Exact search's time grows with the rows it reads:

```text
rows read      exact search   pg_pinecone
      860         13.6 ms        4.6 ms
  185,624        149.3 ms       14.6 ms
  503,480        378.5 ms        3.8 ms   (no filter)
```

Indexes: HNSW about 1.5 GB, built in about 30 s; pg_pinecone 67 MB, 20 s.

## Why the filter breaks

Every search in this app is the same SQL:

```sql
SELECT ... FROM objects WHERE department = $1 ORDER BY embedding <=> $2 LIMIT 10;
```

pgvector's HNSW index filters after it searches. It collects the 40 nearest objects in the whole museum (`hnsw.ef_search`, default 40), and only then does Postgres drop the ones outside your department. Ask for 10 paintings in Islamic Art and only one of those 40 is from Islamic Art, so you get one row back.

pgvector's fixes only partly help. Raising `ef_search` to 200 collects more candidates, but small departments still come back short. Iterative scan keeps collecting until the page is full or it has scanned `hnsw.max_scan_tuples` rows (20,000 by default), and the rows it adds are often not the closest. Exact search is always right, but it reads every row in the department, so it slows down as the department grows.

pg_pinecone takes the filter column when you create its index and applies the filter while it searches, so it keeps going until it has 10 rows from your department. This means it won't make the same misses that pgvector does.

## The switch

This app runs two Postgres containers with the same data. `pgvector` keeps its HNSW index; `pinecone` has been switched to pg_pinecone. `app.load` does the switch for you, using `SWITCH_STATEMENTS` in `app/db.py`. To do the same on your own pgvector database:

1. Use the pg_pinecone image, which includes pgvector, and preload the library. Preloading starts pg_pinecone's background worker, which the remote engine below needs.

   ```diff
   -    image: pgvector/pgvector:0.8.7-pg17
   +    image: pineconeteam/pg_pinecone:0.13.0-pg17
        command:
          - postgres
   +      - -c
   +      - shared_preload_libraries=pg_pinecone
   ```

2. Create a pg_pinecone index with your filter column, then drop the HNSW index. The HNSW index keeps serving queries while the new one builds.

   ```sql
   CREATE EXTENSION IF NOT EXISTS pg_pinecone;
   SELECT pinecone.create_index('objects', 'embedding', filter_column => 'department');
   DROP INDEX objects_embedding_hnsw;
   ```


## Moving search to Pinecone

Everything above runs inside Postgres on pg_pinecone's `native` engine, with no Pinecone account. The same index can run on the `remote` engine instead: Pinecone stores and searches the vectors, and Postgres keeps the rows and your SQL. Use it when the table outgrows one Postgres server, or when you don't want vector search competing with your transactions.

Try it on a 20,000-object sample. Copying the full collection would use most of a free Starter plan: roughly 1.6 million of its 2 million monthly write units, and 1.5 GB of its 2 GB of storage. Loading the sample replaces the data in both databases, so run `uv run python -m app.load` again afterwards to get the full collection back for the comparisons above.

```bash
uv run python -m app.load --size 20000
```

Put a free Starter API key in `PINECONE_API_KEY`, then open psql in the `pinecone` container with the key passed through:

```bash
docker compose exec -e PINECONE_API_KEY pinecone psql -U postgres -d met
```

```sql
\getenv key PINECONE_API_KEY
SELECT pinecone.set_api_key(:'key');
SELECT pinecone.set_engine('objects', 'remote');
SELECT table_name, mode, index_name, backlog FROM pinecone.status();
```

pg_pinecone creates a Pinecone index and copies the vectors to it in the background. `mode` is `promoting` while the copy runs, and queries keep using the native index until it finishes. The department filter moves with it as Pinecone metadata. On the 20,000-object sample, once Pinecone had indexed the copy (about a minute), filtered searches found 9 or 10 of the exact top 10 in 100 to 400 ms. If a copy doesn't finish, for example because the plan ran out of write units, the partial index stays in the [Pinecone console](https://app.pinecone.io/); delete it there.

To switch back:

```sql
SELECT pinecone.set_engine('objects', 'native');
```

The call returns at once, but the switch takes longer. Queries stay on Pinecone until pg_pinecone's background worker starts rebuilding the native index. While it rebuilds, searches that use the index and writes to the table wait. When the rebuild succeeds, pg_pinecone deletes the Pinecone index. The table is back on `native` when it no longer appears in `SELECT table_name, mode FROM pinecone.status();`.

## Remix this example with agents

To apply this to your own project, clone the repo and give your agent this prompt:

```text
Read SPEC.md and README.md in this folder. In my project, find the vector searches that combine
a WHERE filter with ORDER BY embedding <=>. Measure how many rows they return and their recall
against an exact search, then switch that table to pg_pinecone with a filter column the way
app/db.py does, and show me the numbers before and after.
```

Or change this app instead:

```text
Read SPEC.md and AGENTS.md. Change the filter column swap point from department to culture,
reload with app.load, and make AGENTS.md Verify pass.
```

## How it's built

Each box below is a file and the function in it that does the work; arrows point from the caller to what it calls. The app has two paths:

- **Loading** (`app.load`): `data/fetch.py` downloads the Met's CSV and checks its checksum. `app/load.py` embeds each object with `app/embed.py`, copies the rows and vectors into both Postgres containers, and builds an HNSW index in each. Then `app/db.py` switches the `pinecone` container to pg_pinecone.
- **Searching**: a search on the page goes to `app/web.py`, which hands it to `app/methods.py` to run five ways. The scorecard (`app/scorecard.py`) runs the same 380 searches from the command line and saves the results the page shows. Both end in `app/search.py`, which sends the same SQL to the `pgvector` and `pinecone` containers defined in `compose.yaml`.

```mermaid
flowchart LR
  fetch[data/fetch.py verified_csv] --> load[app/load.py load_collection]
  load --> embed[app/embed.py embed_texts]
  load --> switch[app/db.py switch_to_pinecone]
  web[app/web.py search_objects] --> methods[app/methods.py compare_methods]
  card[app/scorecard.py run_all] --> timed[app/search.py search_with_settings]
  methods --> timed
  timed --> pgv[(compose.yaml pgvector)]
  timed --> pc[(compose.yaml pinecone)]
```

## Deploy

Run the Quickstart on the host with `uvicorn --host 0.0.0.0`. Point it at other databases with `PGVECTOR_URL` and `PINECONE_URL`.

## Credits

Data and image links: The Metropolitan Museum of Art Open Access, CC0. This project is not affiliated with or endorsed by the Met. Embeddings: `intfloat/e5-base-v2`, MIT license.
