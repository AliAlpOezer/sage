# Context index — sage

Route by the **shape of the task**, not by topic name. Load one file. Two only if the
task genuinely spans two rows.

| If the task is… | Load | ~tok |
|---|---|---|
| "what's the state / what's next / what's blocked / is X done" | `STATUS.md` | 400 |
| build a feature, change behaviour, "where does X live", "how does X flow" (ports, adapters, ingest/query pipeline, API) | `architecture.md` | 900 |
| "why is it like this", proposing a rewrite, replacing a library, backend, or model | `decisions.md` | 700 |
| something is broken, flaky, slow, or behaves unexpectedly (ingest, Qdrant lock, uvicorn, evals) | `gotchas.md` | 600 |
| knowledge graph, Neo4j, GraphRAG, graph retrieval strategies, their decision nodes | `graph.md` | 2800 |
| does a retrieval change pay off: recall, precision, F1, hybrid vs graph, agentic search, extraction cost | `retrieval-evidence.md` | 1500 |
| Cloudflare, deploying sage or Atlas, hosting cost, public access | `hosting.md` | 600 |
| anything else, or unclear | `STATUS.md` | 400 |

Bug reports usually want `gotchas.md` first — check it before reading code. If the
symptom isn't listed there, then load `architecture.md`.

Refactor and "can we switch to X" requests (e.g. swap embedder, vector store, generator
model) want `decisions.md` first. The answer is often already there, and re-litigating a
settled decision is the most expensive way to be wrong.

Do not read this file's targets speculatively. Do not read all four.
