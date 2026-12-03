# pg_pinecone examples

Sample apps for [pg_pinecone](https://docs.pinecone.io/guides/pg-pinecone/quickstart), a Postgres extension from Pinecone. Each folder is a self-contained app with its own README, Docker Compose file and Python project, so you can clone the repo and run any one of them on its own.

## Available examples

| App | What it shows |
|---|---|
| [filtered-search-with-pg-pinecone](filtered-search-with-pg-pinecone/) | Add a `WHERE` filter to a pgvector HNSW search over 503,480 Met Museum objects and it comes back short. The same SQL on pg_pinecone returns a full page every time, and at least 9 of the true top 10 on 93% of searches. |

## Contributing

Built something with pg_pinecone, or want us to build an example? Open an issue. See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

Apache 2.0. See [LICENSE](LICENSE).
