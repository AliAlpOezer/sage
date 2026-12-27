# sage

Ask a question about the LangChain, Langfuse, Qdrant, Neo4j or Ragas docs and get an answer that
cites the pages it came from.

**Try it: [atlas.alialp.workers.dev/ask](https://atlas.alialp.workers.dev/ask)** (free, no sign-up; 5
questions a minute and 20 a day per visitor).

sage is a retrieval-augmented generation (RAG) system built from scratch as a learning
project. It does not use LangChain or LlamaIndex to do the RAG part: chunking, embedding,
search, fusion, reranking, context assembly and the knowledge graph are all hand-written,
so every step is visible and can be measured on its own.

**Highlights**

- **Retrieval F1 of 0.93** on 36 questions that were not used for tuning, over all six doc sites.
  Dense search alone gets 0.50, hybrid search 0.56.
- **Focused retrieval**: a small model plans extra searches, then keeps only the passages that
  state the answer. It runs on free models, with a second one as backup.
- **Hybrid search**: dense vectors plus BM25 keyword search, both in Qdrant, merged with a
  hand-written Reciprocal Rank Fusion (RRF).
- **Knowledge graph on Neo4j**: the docs' structure (pages, headings, passages, links,
  code symbols) as a graph, searched with one-hop expansion (`graph-local`) or with
  LLM-written Cypher queries (`text2cypher`, GraphRAG style); plus a second graph of
  LLM-extracted entities and relations (`graph-entity`), to test whether paying for
  extraction beats the free structure.
- **Measured**: 148 questions labeled with the facts a complete answer needs score the
  retrieval; [RAGAS](https://docs.ragas.io/) and a check that sage declines what the docs
  cannot answer score the written answers.
- **Six doc sites**: LangChain, Langfuse, Qdrant, Neo4j, neo4j-graphrag and RAGAS.
- **Ports and adapters**: every stage is swappable from `.env`, served over a CLI and a
  FastAPI endpoint.

```text
$ uv run python -m sage.ask "How do I combine dense and sparse vectors in one Qdrant query?"

Use Qdrant's hybrid query with prefetch and RRF fusion. Run separate searches for the
sparse and dense vectors in one request, then fuse the results:

  client.query_points(
      collection_name="products",
      prefetch=[
          models.Prefetch(query=sparse_vector, using="sparse", limit=100),
          models.Prefetch(query=dense_vector, using="dense", limit=100),
      ],
      query=models.FusionQuery(fusion=models.Fusion.RRF),
      limit=10,
  )

This combines sparse precision with dense semantics natively, without an external
reranker [2]. Sparse and dense vectors must have different names within the collection [1].

Sources:
  [1] Collections - https://qdrant.tech/documentation/manage-data/collections/index.md
  ...
```

## How it works

There are two pipelines. Ingestion runs once to build the index; the query pipeline runs
for every question.

```text
INGESTION   doc sites ──> fetch pages ──> chunk ──> embed ──> vector store (Qdrant)
                                     └──> structure ──> knowledge graph (Neo4j)

QUERY       question ──> retrieval strategy ──> arrange context ──> LLM ──> cited answer

FOCUSED     question ──> plan searches ──> dense + BM25 for each ──> RRF ──> keep the passages
(served)                                                                     that state the answer
```

Every stage sits behind a small interface (a Python `Protocol`, called a *port*) in
[`src/sage/ports.py`](src/sage/ports.py). Each concrete backend is an *adapter* in
[`src/sage/adapters/`](src/sage/adapters/) that registers itself under a name. You pick
the adapters in `.env`, so swapping a backend means writing one adapter, not editing the
pipeline.

| Port                | What it does                              | Adapters                                  |
| ------------------- | ----------------------------------------- | ----------------------------------------- |
| `Chunker`           | Splits a page into passages               | `recursive`, `fixed`, `structural`, `contextual` |
| `Embedder`          | Turns text into vectors                   | `openrouter` (`openai/text-embedding-3-small`) |
| `VectorStore`       | Stores vectors, finds the nearest ones    | `qdrant` (embedded on disk, or Qdrant Cloud) |
| `SparseRetriever`   | Keyword search                            | `bm25` (sparse vectors in Qdrant)         |
| `Reranker`          | Re-scores candidates with a cross-encoder | `none`, `cohere`, `bge`                   |
| `GraphStore`        | Reads and writes the knowledge graph      | `neo4j` (AuraDB Free)                     |
| `RetrievalStrategy` | Turns a question into ranked passages     | `vector`, `focused`, `graph-local`, `graph-entity`, `text2cypher`, `agent` |
| `Generator`         | Writes the answer                         | `openrouter`, `omniroute`                 |

## Retrieval strategies

The interesting part of the project is comparing different ways to find the right
passages. Each strategy stands on its own and is selected with `SAGE_STRATEGY`.

- **`focused`** (what the app serves). A small free model adds searches to the question,
  hybrid search runs for each, the results are merged with RRF, and the model keeps only the
  passages that state the answer. So a question gets as many passages as it needs, usually two
  or three, instead of a fixed five.
- **`vector`** (the default in code). Dense search in Qdrant. Optionally adds BM25 keyword
  search, merges both lists with RRF, and reranks the result with Cohere.
- **`graph-local`**. Starts from the passages closest to the question, then walks one hop
  through the knowledge graph: neighbouring passages, the rest of the section, linked
  pages, and passages that mention the same API symbol. A passage that several good
  starting points lead to ranks higher, which is what a question spanning two pages needs.
- **`graph-entity`**. The same walk as `graph-local`, over a different graph: an LLM
  read every passage once and listed the classes, functions, products and concepts it
  names, and how they relate. Passages that share an entity, or mention entities the
  LLM related, are one hop apart even when the docs never link them.
- **`text2cypher`**. An LLM writes a Cypher query against the graph. A guard rejects
  anything that writes, the query runs read-only with a row cap, and one retry fixes
  errors. Built for counting and listing questions ("which pages mention X?"), not for
  explaining a concept.
- **`agent`**. An LLM looks at what the question's own search found and adds the searches
  still missing, using the other strategies as tools (`SAGE_AGENT_TOOLS`). The result
  lists are merged with RRF.

The knowledge graph is built from the structure of the docs, with no LLM calls: pages,
their heading tree, passages, links between pages, and the code symbols each passage
mentions. Every design choice and its rejected alternatives are written down in
[`docs/context/graph.md`](docs/context/graph.md).

## Results

### Finding the right passages

Each question is labeled with the facts a complete answer needs and every passage that states
one. Recall is the share of facts found, precision the share of returned passages that state
one. These are 36 harder questions over all six sites (lists, broad questions, questions with
several parts), none of them used for tuning:

| Setup                       |    Recall | Precision |        F1 | Passages returned |
| --------------------------- | --------: | --------: | --------: | ----------------: |
| dense search                |     0.729 |     0.400 |     0.499 |               5.0 |
| hybrid search (dense, BM25) |     0.805 |     0.461 |     0.561 |               5.0 |
| **focused** (served)        | **0.956** | **0.922** | **0.930** |               2.6 |

The gain of `focused` over dense search is 0.43, with a 95% interval of 0.33 to 0.54. On 30
other held-out questions about LangChain alone, hybrid search with Cohere reranking got 0.69
and `graph-local` 0.48, no better than dense search with 0.54. That is why the app uses neither
a reranker nor the graph.

An LLM labeled these questions; on the first set, a blind second pass agreed on 97% of 180
passages. Full tables:
[unseen questions](evals/runs/retrieval_new.md), [the other sites](evals/runs/retrieval_sites.md),
[held-out LangChain questions](evals/runs/retrieval_test.md).

### Writing the answer

Ten models wrote answers from the same passages, for the 36 questions above and 14 the docs do not
answer. An independent model checked which facts each answer states
([`evals/runs/generators.md`](evals/runs/generators.md)). sage serves the one that states
the most, the free INTELLECT-4 (93% of the facts, no wrong refusals); DeepSeek V4.1 Flash (92%) steps in when it is busy.

Earlier setups were scored with RAGAS on a hand-labeled set of 36 questions
([`evals/ragset_v1.jsonl`](evals/ragset_v1.jsonl)): 22 the docs can answer and 14 they
cannot. The unanswerable ones are scored by whether sage declined to answer. **The
current setup has no RAGAS scores yet**:

| Variant        | Faithfulness | Answer relevancy | Context precision | Context recall | Right page in top 5 |
| -------------- | -----------: | ---------------: | ----------------: | -------------: | ------------------: |
| baseline       | 0.967        | 0.781            | 0.656             | 0.720          | 0.773               |
| hybrid         | 0.951        | 0.734            | 0.797             | 0.735          | 0.727               |
| rerank-cohere  | 0.961        | 0.723            | **0.896**         | 0.759          | 0.773               |
| hybrid-rerank  | 0.891        | 0.708            | 0.842             | **0.800**      | **0.818**           |

All four declined all 14 unanswerable questions. Reranking gives the clearest gain
(context precision +0.24). With only 22 answerable questions, differences under about
0.05 are noise. Full table: [`evals/runs/compare.md`](evals/runs/compare.md).

These scores come from a July 2026 crawl and an older answer prompt. The evals have since moved
to a frozen snapshot of the docs, so that every strategy is scored on the exact same pages; the
re-run is pending.

## Getting started

You need [uv](https://docs.astral.sh/uv/) and an [OpenRouter](https://openrouter.ai/) API
key with a little credit (embedding all LangChain docs costs about $0.03; the default
generator is a free model).

```sh
git clone https://github.com/AliAlpOezer/sage.git
cd sage
uv sync
cp .env.example .env          # then set OPENROUTER_API_KEY_1
uv run python -m pytest
```

`.env.example` is set up the way the app is served: the `focused` strategy on free models. A
question makes about three free model calls, and OpenRouter allows 1,000 a day once an account
has bought $10 of credit.

### 1. Build the index

```sh
uv run python -m sage.ingest
```

This reads each doc site's sitemap, fetches every page as markdown, chunks, embeds and
stores the passages. It prints one line per stage and ends with the number of vectors
stored. Re-running is safe: a passage's id is a hash of its URL and text, so unchanged
passages are overwritten in place, not duplicated.

By default only the LangChain docs are indexed. `SAGE_SOURCES` adds more sites:
`langchain`, `langfuse`, `qdrant`, `neo4j`, `neo4j-graphrag`, `ragas`.

### 2. Ask a question

```sh
uv run python -m sage.ask "How do I use create_agent?"
uv run python -m sage.ask -k 4 "..."     # give the LLM at most 4 passages
```

`[n]` in the answer refers to the numbered source list printed under it.

### 3. Or run it as an API

```sh
uv run python -m uvicorn sage.api:app --port 8000
```

- `POST /ask` with `{"question": "...", "k": 5}` returns `{answer, strategy, sources}`
- `GET /health`

On Windows use `python -m uvicorn` as shown; `uv run uvicorn ...` fails on some setups.

> The embedded Qdrant store allows one process at a time. Stop the API server before
> you re-ingest, or you will see `already accessed by another instance`.

### Optional: the knowledge graph

The graph strategies need a Neo4j database; the free tier of
[Neo4j AuraDB](https://neo4j.com/product/auradb/) is enough. Put its credentials in
`.env` (`NEO4J_URI`, `NEO4J_USERNAME`, `NEO4J_PASSWORD`), then:

```sh
uv run python -m sage.snapshot freeze langchain-2026-11-16 --sources langchain
SAGE_SNAPSHOT=langchain-2026-11-16 uv run python -m sage.graph.build
SAGE_STRATEGY=graph-local uv run python -m sage.ask "..."
```

The `graph-entity` strategy needs the extracted graph too. Extraction calls the LLM
once per four passages (about 1,200 calls) and caches every result on disk, so it can
stop at a quota limit and continue later. Repeat the first command until it reports
complete:

```sh
SAGE_SNAPSHOT=langchain-2026-11-16 uv run python -m sage.graph.extract
SAGE_SNAPSHOT=langchain-2026-11-16 uv run python -m sage.graph.build extracted
SAGE_STRATEGY=graph-entity uv run python -m sage.ask "..."
```

A snapshot freezes the crawled pages on disk, so the vector index and the graph are
built from exactly the same text. The graph refuses to answer if it was built from a
different snapshot or embedding model.

## Configuration

All settings live in `.env`. [`.env.example`](.env.example) lists every one with its
default and a short explanation. The ones you are most likely to change:

The defaults are the ones in code; `.env.example` overrides some of them.

| Variable               | Default          | Meaning                                           |
| ---------------------- | ---------------- | ------------------------------------------------- |
| `OPENROUTER_API_KEY_1` | (required)       | More keys (`_2`, `_3`, ...) rotate on rate limits |
| `SAGE_GENERATOR`       | `omniroute`      | `openrouter`, or a local OmniRoute gateway        |
| `SAGE_GENERATION_MODEL` | (the generator's) | Model that writes the answer, comma-separated backups |
| `SAGE_STRATEGY`        | `vector`         | `vector`, `focused`, `graph-local`, `graph-entity`, `text2cypher`, `agent` |
| `SAGE_FOCUS_MODEL`     | (the generator's) | Models that plan and pick for `focused`, comma-separated backups |
| `SAGE_SPARSE_RETRIEVER`| `none`           | `bm25` turns on hybrid search                     |
| `SAGE_RERANKER`        | `none`           | `cohere` (needs `COHERE_API_KEY`)                 |
| `SAGE_SOURCES`         | `langchain`      | Comma-separated doc sites to index                |
| `SAGE_QDRANT_URL`      | (empty)          | Use Qdrant Cloud instead of the local store       |
| `SAGE_TOP_K`           | `5`              | Passages given to the LLM; a ceiling for `focused` |

## Running the evals

The eval harness runs a named variant, either the retrieval alone or end to end: generate an
answer for each of the 36 RAGAS questions, score them, write a scorecard. It resumes where it
stopped, which matters on free-tier rate limits.

```sh
uv sync --group eval
uv run python -m sage.evals.harness retrieval baseline focused-open
uv run python -m sage.evals.harness run rerank-cohere
uv run python -m sage.evals.harness compare      # rebuilds evals/runs/compare.md
```

How the question sets were built and labeled: [`evals/README.md`](evals/README.md).

## Project layout

```text
src/sage/
  ports.py          the interfaces every stage implements
  adapters/         one module per backend (Qdrant, OpenRouter, BM25, Cohere, Neo4j, strategies)
  factory.py        turns names from .env into adapter instances
  config.py         every setting, read from .env
  sources.py        the doc sites sage can index
  loader.py         sitemap crawl and page fetch
  ingest.py         ingestion pipeline        (python -m sage.ingest)
  service.py        the one query loop, shared by CLI and API
  assembly.py       orders passages in the prompt (best ones at the edges)
  ask.py, api.py    CLI and HTTP front ends
  snapshot.py       frozen page snapshots     (python -m sage.snapshot)
  graph/            graph schema, markdown parser, graph builder
  evals/            retrieval scores, RAGAS harness, abstention check, scorecards
evals/              question sets, eval runs, snapshot manifests
docs/context/       short design notes: architecture, decisions, gotchas, graph
deploy/             systemd services and the install script for a server
docs/wiki/          longer explainers and every decision with its trade-offs
tests/              pytest suite, runs offline
```

## Design notes

- [`docs/context/architecture.md`](docs/context/architecture.md): where everything lives and how a query flows.
- [`docs/context/decisions.md`](docs/context/decisions.md): why each library, model and backend was chosen.
- [`docs/context/retrieval-evidence.md`](docs/context/retrieval-evidence.md): which retrieval changes paid off, with the numbers.
- [`docs/context/graph.md`](docs/context/graph.md): the knowledge graph design, decision by decision.
- [`docs/context/gotchas.md`](docs/context/gotchas.md): things that broke and why.
- [`docs/context/STATUS.md`](docs/context/STATUS.md): what is done and what is next.

## The live demo

```text
browser ──> Atlas (Next.js on Cloudflare Workers) ──> private Cloudflare Tunnel ──> sage (own server)
```

[Atlas](https://atlas.alialp.workers.dev/ask) is a separate front end in its own repository. It
limits questions per visitor and calls `POST /ask`; sage listens only on its own machine and has no
public address. `sh deploy/deploy.sh <ssh host>` installs or updates sage as a systemd service.
Design and alternatives: [`docs/context/hosting.md`](docs/context/hosting.md).

## Tech stack

Python 3.12, uv, FastAPI, Qdrant, Neo4j, OpenRouter, Cohere Rerank, RAGAS,
pytest, ruff.
