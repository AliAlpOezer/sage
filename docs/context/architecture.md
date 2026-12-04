# Architecture — sage

Budget: 900 tokens. This file answers "where does X live" and "how does X flow" without
the agent having to read the tree. Self-contained — never defer to another context file.

## Shape

Sage is a from-scratch RAG (retrieval-augmented generation) system over the LangChain
docs (since 2026-11-10 also the Langfuse, Qdrant and Neo4j docs), built as a learning
project. Two pipelines: **ingestion** (load pages from each doc site's sitemap → chunk →
embed → upsert into a vector store, 512 chunks per round) and **query**
(embed the question → top-k vector search → assemble context → generate a cited
answer). Every stage — chunker, embedder, vector store, generator — is a `Protocol`
("port") in `src/sage/ports.py`; concrete adapters live in `src/sage/adapters/` and
self-register with a factory (`src/sage/factory.py`) keyed by names read from `.env`
(via `src/sage/config.py`'s `Settings.from_env()`). Swapping a backend means writing one
adapter and registering it — nothing else changes. The query loop is shared by a CLI
(`sage.ask`) and a FastAPI HTTP layer (`sage.api`) consumed by a separate Next.js UI
(`../atlas`, sibling repo, out of scope here) via `POST /ask`.

## Map

| Path | Holds |
|---|---|
| `src/sage/ports.py` | The four Protocols: `Chunker`, `Embedder`, `VectorStore`, `Generator`. |
| `src/sage/adapters/` | One module per backend, self-registering with the factory (OpenRouter embedder/generator, Qdrant store, chunkers). |
| `src/sage/factory.py` | `register_*` decorators + `make_*` builders keyed by `Settings`; also caches the Qdrant client as a process-long singleton per (store, path, collection). |
| `src/sage/config.py` | Frozen `Settings` dataclass, `Settings.from_env()` — all `.env` / `SAGE_*` knobs. |
| `src/sage/sources.py` | `DocSource` registry (`langchain`, `langfuse`, `qdrant`, `neo4j`): sitemaps, URL prefixes, how the site serves markdown (URL suffix or `Accept: text/markdown`), boilerplate cleaner. Selected by `SAGE_SOURCES`. |
| `src/sage/loader.py` | Sitemap parse (follows sitemap indexes) + concurrent markdown-page fetch → `Page` objects, per source. |
| `src/sage/ingest.py` | Ingestion pipeline entry point: `python -m sage.ingest`. |
| `src/sage/assembly.py` | Arranges ranked chunks into context ("edges-first" ordering, addressing lost-in-the-middle). |
| `src/sage/service.py` | `answer(question, k) -> Answer{answer, sources, strategy}` - the shared query loop used by both CLI and API: runs the `RetrievalStrategy` named by `SAGE_STRATEGY` (default `vector`), arranges, generates. `EmptyIndex` (from `ports.py`) propagates if the strategy's store is empty. |
| `src/sage/adapters/vector_strategy.py` | The `vector` strategy: dense search, optional BM25 + RRF, rerank, cut to k. Graph strategies register beside it and never call it. |
| `src/sage/adapters/graph_local.py` | The `graph-local` strategy: seeds from Neo4j's vector index, one hop over the structural graph, RRF of similarity and support (`graph.md` G20). Reads only through `GraphStore.read`. |
| `src/sage/adapters/graph_entity.py` | The `graph-entity` strategy: the same seeds, hop and ranking as `graph-local` (shared in `adapters/graph_rank.py`), over the LLM-extracted `Extracted` namespace: passages sharing an entity, or mentioning a related one (`graph.md` G24-G29). |
| `src/sage/adapters/text2cypher.py` | The `text2cypher` strategy: an LLM (`ChatModel` port, `SAGE_TEXT2CYPHER_MODEL`) writes one Cypher query over the structural schema; a guard refuses writes, the query runs capped and read-only, one correction on error or no rows; its rows become one excerpt with no page URL (`graph.md` G12, G21-G23). |
| `src/sage/graph/current.py` | `check_build`: every graph strategy refuses a graph built from another snapshot (or, if it embeds questions, another embedding model). |
| `src/sage/snapshot.py` | Frozen page snapshots: `freeze <name>` crawls once and pins it; `SAGE_SNAPSHOT=<name>` makes `load_pages` read it from disk, hash-verified, no network. Manifest (url + sha256) in `evals/snapshots/<name>.json` (committed), content in `data/snapshots/<name>/` (local). |
| `src/sage/graph/` | Knowledge graph: `schema.py` (labels, keys, namespaces, `Node`/`Edge` records), `markdown.py` (sections, links, symbols; fence-aware), `structural.py` (pages -> records, pure), `extract.py` (`python -m sage.graph.extract`: LLM entities per chunk into the resumable cache `data/extractions.jsonl`), `entities.py` (cache -> records, provenance checked), `build.py` (`python -m sage.graph.build [structural|extracted]`: embed, merge, prune). Design record: `graph.md`. |
| `src/sage/adapters/neo4j_store.py` | `GraphStore` port adapter, the only module importing `neo4j`. Keyed `MERGE` writes stamped with a build id; `read()` runs in a read-access transaction. `NEO4J_URI/USERNAME/PASSWORD/DATABASE` in `.env`. |
| `src/sage/adapters/tracing.py` | `Tracer` port adapters: `none` and `langfuse` (the only module importing `langfuse`, lazily). `SAGE_TRACER`; defaults to `langfuse` when both Langfuse keys are set. `service.answer` opens the trace; strategies, generator and `Neo4jStore.read` add steps. |
| `src/sage/api.py` | FastAPI app: `POST /ask {question, k?}` → `{answer, strategy, trace_id, sources}`, `GET /health`. CORS is wide open (`allow_origins=["*"]`) — dev only. |
| `src/sage/ask.py` | Thin CLI over `service.answer`: `python -m sage.ask "question" [-k N]`. |
| `src/sage/models.py` | `Chunk` (incl. `make_id`), `ScoredChunk`, `Page`. |
| `src/sage/evals/` | RAGAS eval harness: `judge.py`, `dataset.py`, `harness.py` (config-driven variant runs), `scorecard.py`, `label_helper.py` / `build_ragset.py` (worksheet → hand-labeled eval set), `bench_judges.py`, `smoke.py`. |
| `evals/` | Eval data at the repo root (not under `src/`): candidate questions, the fillable labeling worksheet, and (once built) the hand-labeled `ragset_v1.jsonl`. See `evals/README.md` for the full workflow. |
| `data/qdrant/` | Local embedded Qdrant storage (gitignored). File-locked to one process. Collections: `tech-docs` (local copy of what the app serves from Qdrant Cloud), `langchain-2026-11-16` (the eval corpus since 2026-11-16, ingested from the snapshot of that name; the harness pins every variant to it via `EVAL_CORPUS`/`EVAL_SNAPSHOT`) and `langchain-docs` (the July live crawl behind every score dated before 2026-11-16; kept, no longer scored). |
| `tests/` | pytest: `test_assembly.py`, `test_chunker.py`, `test_factory.py`. |

## Boundaries

- Nothing outside `src/sage/adapters/` may import a concrete backend SDK (Qdrant client,
  OpenRouter/httpx calls) directly — everything goes through the `ports.py` Protocols and
  the factory. This is the entire point of the port/adapter split.
- `service.py` is the one query-loop implementation; `ask.py` (CLI) and `api.py` (HTTP)
  are both thin wrappers over it — do not duplicate query logic into either.
- Ingestion (`ingest.py`) and the API (`api.py`) both open the Qdrant local-mode client,
  which is single-process/file-locked — they must not run concurrently.

## External dependencies

- **OpenRouter** — embeddings (`openai/text-embedding-3-small`, paid, ~$2e-7/query) and
  generation (currently a `:free` model, rate-limited/best-effort upstream). Needs
  `OPENROUTER_API_KEY_1` (more numbered keys rotate on 429, see `src/sage/openrouter.py`).
- **Qdrant** — embedded local mode (no server/Docker needed), data at `data/qdrant/`.
- **Groq / Gemini** (optional) — alternative judge-LLM providers for RAGAS evals, since
  OpenRouter's free tier is too rate-limited for eval runs (8 req/min).
- **Langfuse** (optional) — trace store (cloud.langfuse.com, free Hobby tier).
  `LANGFUSE_PUBLIC_KEY/SECRET_KEY/BASE_URL`; without keys nothing is sent.
- **Atlas** (`../atlas`, sibling repo) — Next.js UI that proxies to this API via
  `SAGE_API_URL`; not part of this repo.
