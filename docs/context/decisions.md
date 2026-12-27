# Decisions — sage

One entry per settled decision, newest first — stops an agent from cheerfully
re-proposing something already rejected.

### INTELLECT-4 (free) writes the answers, DeepSeek V4.1 Flash is its backup
Date: 2026-12-27 · Status: settled by measurement; Alp knows the backup is paid · revisit-if
INTELLECT-4 stops being free, or a new model beats it in `evals.generators`
Same passages and prompt for every model, 36 answerable and 14 unanswerable questions
(`evals/runs/generators.md`). On the 35 questions both answered, INTELLECT-4 states 0.943 of the
facts and Nemotron 3.5 Super (served until now) 0.905, a difference of +0.038 [+0.010, +0.070]. No wrong refusals, all
14 unanswerable ones declined. It was busy for 15 of 50 calls, so it needs a backup: DeepSeek V4.1
Flash never failed, takes 1.5 s instead of 5 and costs about $0.0001 an answer.
Rejected: GLM 5.3 free (busy on all 50 calls); Particle-1 free (busy on 15, no better than
Nemotron); Nemotron 3.5 Lightning (0.835); Qwen4 35B (0.928, but answered one unanswerable
question); Kimi K3.2 Flash, Muse Ember 1.1 and Hy4.1 Flash (no measurable gain over DeepSeek).
The models that plan and pick for `focused` are unchanged: changing them needs new labeled questions.

### No graph in retrieval, and no questions about the documentation itself
Date: 2026-12-25 · Status: settled (Alp) · revisit-if questions appear whose facts text search
does not find
The structural graph holds none of the 34 facts (of 255) the served search misses, and scores
below dense search alone (`retrieval-evidence.md`). Counting and "which pages" questions, where
it would win, are not what sage is for.
Rejected: extending the graph to the other five sites; entity extraction for all six (about
6,000 free calls, at most 8 facts to gain on the tested questions).

### The app serves `focused` on free models, without a reranker
Date: 2026-12-25 · Status: settled by Alp's terms (F1 of at least 0.9; free, credit only as the last
resort) · revisit-if both free models go, or 1,000 free calls a day stop being enough
F1 0.930 on 36 unseen questions over all six sites (`retrieval-evidence.md`). Questions need 1 to 8
passages, so a fixed five costs precision or recall. The model picks from the 60 best merged
passages; a second free model is asked when the first is busy or picks nothing.
Rejected: Cohere rerank (same score on 64 questions, and its trial key stops after 1,000 calls a
month, which took the app down); DeepSeek V4.1 Flash (no measurable gain, about $0.001 a question); a
cut-off on the reranker's score (tuning half, F1 0.85 at best); the `agent` loop (not scored on the
fact labels).

### Keyword search runs in Qdrant as sparse vectors, not in process
Date: 2026-12-25 · Status: settled (Alp: nothing that costs memory on the Mac) ·
revisit-if the vector store is swapped for one without sparse vectors
BM25 weights are computed at ingest (`adapters/lexical.py`) and stored beside the dense
vector; Qdrant applies the IDF. Identifiers count whole and in parts, the page title and
URL words are searchable, and the reranker sees title + heading path. Same questions,
top 5: `hybrid-rerank` page F1 0.367 -> 0.470 (`retrieval-evidence.md`). Consequences: a
collection from before this date is refused (`MissingKeywordVectors`) until copied with
`python -m sage.copy_collection`; the evals no longer pin the local store. The average
document length is a constant, so adding chunks never changes stored weights.
Rejected: `rank_bm25` in memory (rebuilt per process from every chunk); Qdrant's own
`qdrant/bm25` model (not measured; no say over how identifiers and titles are treated); heading text in the dense embeddings
(unmeasured, changes chunk ids, so graph and vector arms would no longer share chunks).

### The app serves hybrid (BM25 + dense, RRF) plus Cohere rerank
Date: 2026-11-15 · Status: superseded 2026-12-25 by `focused` (Alp) · revisit-if `hybrid-rerank` scores below
`rerank-cohere` on the same generator and judge
Same generator and judge, answerable n=22: context precision baseline 0.656, hybrid
0.797, rerank-cohere 0.896; faithfulness and recall flat or slightly up. Answer relevancy
fell ~0.05 on both (uninspected). `.env` sets `SAGE_SPARSE_RETRIEVER=bm25` and
`SAGE_RERANKER=cohere`; the harness pins both off in `EVAL_CORPUS` so the baseline arm
stays dense-only, and the `hybrid-rerank` variant scores the served stack. Cost
accepted: the combination itself was unscored when chosen, every query pays one Cohere
call, and the in-memory BM25 index is rebuilt per process from the whole collection.
Rejected: rerank only (simpler, best single number, but hybrid is kept as a showcase
stage and for lexical queries such as class names).

### OpenRouter keys rotate on 429 inside an httpx transport
Date: 2026-11-09 · Status: settled · revisit-if Alp stops wanting the free keys used
(credit was bought on key 2's account the same day; 402 now rotates too, so paid calls
find the funded key, and each `pool` - chat, embeddings - has its own key pointer)
Keys are numbered `OPENROUTER_API_KEY_1..N` in `.env` (the unnumbered
`OPENROUTER_API_KEY` is gone). One process-wide pointer marks the current key; a
key-level 429 moves it to the next number and the last wraps to `_1`, so later requests
start on the key that last worked. Lives in `src/sage/openrouter.py` as an httpx
transport, which is the one seam shared by the generator and embedder (plain httpx) and
the RAGAS judge (OpenAI SDK under langchain_openai, via injected `http_client`).
Rejected: a per-call key loop in each adapter (the old 2-key version; the judge never
rotated) and re-reading the env var name per request (same behaviour, more I/O).
A 429 whose body carries `error.metadata.provider_name` is the model's *provider*
throttling everyone ("rate-limited upstream"): it is returned without rotating, because
no key gets past it. Caveat accepted: OpenRouter's limits page says "Making additional
accounts or API keys will not affect your rate limits", so rotation may buy nothing.

### Reranker is Cohere Rerank API, not local BGE
Date: 2026-07-28 · Status: settled · revisit-if the bge/qdrant_client in-process crash
(see `gotchas.md`) gets fixed later
Originally chose local BGE (all-free, matches the Nemotron/OpenRouter-free pattern) but
it segfaults on this machine — `qdrant_client` and torch can't coexist in one process,
proven by bisection, not RAM. Switched to the `cohere` adapter (`adapters/rerank.py`,
Cohere Rerank v2, model `rerank-v3.5`): no local model, so it sidesteps the conflict
entirely. Cost accepted: needs a `COHERE_API_KEY` (trial keys support Rerank) and is a
paid external dependency, breaking the all-free stack for this one stage. The `bge`
adapter is left registered (unused, documented as blocked) for if the crash gets fixed.
Day-37 precision stage (baseline `context_precision`=0.593, weakest of the four RAGAS
metrics — see `evals/scorecard_baseline.md`). Chose local BGE cross-encoder over the
Cohere Rerank API to keep the stack all-free/no-API-key, matching the existing
Nemotron/OpenRouter-free pattern. Cost accepted: CPU inference is slow and the model is
a real download (~600MB); an API-based path (Cohere) would have been faster to stand up
but adds a paid external dependency. Implemented as a `Reranker` port (`ports.py`) with
`none` (passthrough, the baseline arm) and `bge` adapters (`adapters/rerank.py`),
selected via `SAGE_RERANKER` / `settings.reranker`, wide-retrieve via `retrieve_k=30`.
Date: 2026-07-06 · Status: settled · revisit-if OpenRouter balance goes positive again
Chose `nvidia/nemotron-3-super-120b-a12b:free` over paid `claude-sonnet-4-6` because the
OpenRouter account went to -$0.14 balance. `openai/gpt-oss-120b:free` was tried first but
its free upstream provider was heavily throttled (1/4 requests returned 200); nemotron
was reliable (3/3) with good grounded, cited answers. Cost accepted: `:free` models are
best-effort upstream — reliability varies day to day. Question embedding is still the
one remaining paid call (~$2e-7/query, cheap enough under the negative balance).

### Qdrant client is memoized as a process-long singleton, not built per request
Date: 2026-07-06 · Status: settled
`factory.make_vector_store` caches one client per (vector_store, qdrant_path,
collection), because embedded Qdrant is single-process/file-locked and a per-request
client left the lock held by a dead traceback whenever a request raised, wedging later
requests. Cost accepted: the API now holds the lock for its entire lifetime — it must be
stopped before (re)ingesting. `factory.reset_vector_store_cache()` exists for tests.

### Ingestion is idempotent per-chunk but never prunes
Date: 2026-07-04 (documented 2026-07-06) · Status: settled
Chunk id = `sha256(source_url + text)` formatted as a UUID (Qdrant requires UUID/int
ids), so re-running ingest upserts each chunk in place rather than duplicating it. Cost
accepted: it only upserts/overwrites, never deletes — when a page's text changes, its
old chunks keep their old ids and linger as orphans, so stored vector count can exceed
the chunk count just embedded. A clean rebuild requires deleting `data/qdrant/` first.

### Corpus source is sitemap.xml, not llms.txt
Date: 2026-07-04 · Status: settled
Chose the sitemap (1418 URLs, append `.md` for markdown) over `llms.txt` because
`llms.txt` hard-truncates at 100K chars and omits the entire `/oss/` section entirely.

### Corpus scope is `/oss/python/` only
Date: 2026-07-04 · Status: settled · revisit-if the JS docs become in-scope
185 of 1418 sitemap pages (~1.2M tokens, ~$0.025 to embed) — the LangChain 1.0 Python
docs the sprint targets. Excludes the JS mirror. Since 2026-11-10 this is the scope of
the `langchain` source and of the evals only (see next entry).

### Corpus is four doc sites; evals stay on LangChain
Date: 2026-11-10 · Status: settled (Alp) · revisit-if a golden set exists for the other sites
The app answers over LangChain, Langfuse, Qdrant and Neo4j docs (`SAGE_SOURCES`, registry
in `src/sage/sources.py`), in one collection `tech-docs`. Scope per site: Langfuse
`/docs`, `/integrations`, `/self-hosting`; Qdrant `/documentation/`; Neo4j
getting-started, Cypher manual, Python driver manual, GenAI plugin (the full Neo4j docs
are 50+ manuals; local-mode Qdrant degrades past ~20k points). The 36-question golden
set was labeled on LangChain alone, so the harness pins every variant to the frozen
`langchain-docs` collection: scores stay comparable, but they say nothing about answer
quality on the three new sites. Rejected: one collection for both (new chunks become
distractors and silently shift every score); a collection per site (needs query routing
before any cross-site question works).

### Built from scratch, no RAG framework
Date: 2026-07-04 · Status: settled
The point of the project is learning the RAG abstractions by hand, so no
LangChain-the-framework is used for the pipeline itself — only `httpx` directly against
OpenRouter's OpenAI-compatible API, so raw request/response shapes stay visible.
(`langchain-*` packages appear only as a dev `eval` dependency, for RAGAS.)

### Vector store: Qdrant embedded local mode first, pgvector planned second
Date: 2026-07-04 · Status: settled · revisit-if pgvector adapter gets built (unbuilt as
of 2026-07-21)
Chosen because it needs no Docker daemon (Docker is installed but usually stopped on
this machine). Cost accepted: single-process file lock and no HNSW tuning — exact search
only, fine at this corpus size.

### Labeling the eval set is never delegated to AI
Date: 2026-07-12 · Status: settled
`evals/candidates_v1.jsonl` (90 questions) is AI-drafted, but turning it into
`ragset_v1.jsonl` requires a human to hand-write each `A[id]:` line on the worksheet;
blank lines are dropped. Rationale (commit message): the eval set is the ground truth
the judge is checked against — if AI writes both, agreement is meaningless.
