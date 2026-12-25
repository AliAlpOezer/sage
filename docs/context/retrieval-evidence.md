---
topic: retrieval-evidence
updated: 2026-12-25
---

# Retrieval evidence - what moves recall, precision and F1

Self-contained. Judge-free measurements on the golden set plus the literature check behind
the 2026-12-25 recommendation. Alp approved the order at the end on 2026-12-25.

## Method (reproducible without an LLM)

Snapshot `langchain-2026-11-16` (4,797 chunks), the 22 answerable golden questions, labels
are pages. Per question, over the top k chunks: recall = labeled pages reached, precision =
share of chunks from a labeled page, F1 of the two, then the mean over questions.
`graph-local` was replayed in process from `build_structure` + `graph_rank` (AuraDB was not
reachable). Check on the setup: dense hit@5 0.636 and hybrid 0.682 equal the harness's own
`source_hit` of 2026-11-29. Intervals are paired bootstraps. Precision is a lower bound:
unlabeled pages can also hold the answer.

## Title and heading context plus reranking is the largest measured gain

Shipped code, top 5, `harness retrieval` on 2026-12-25 (`evals/runs/retrieval.md`):

| variant | recall | precision | F1 | hit | F1 vs dense (95%) |
|---|---|---|---|---|---|
| baseline (dense; what the Mac served before) | 0.538 | 0.236 | 0.299 | 0.636 | - |
| hybrid | 0.629 | 0.309 | 0.384 | 0.727 | +0.084 [+0.003, +0.176] |
| rerank-cohere | 0.652 | 0.327 | 0.413 | 0.727 | +0.113 [+0.036, +0.201] |
| hybrid-rerank (served) | 0.742 | 0.373 | 0.470 | 0.818 | +0.171 [+0.076, +0.270] |
| agent (vector tool only) | 0.742 | 0.400 | 0.495 | 0.818 | +0.196 [+0.101, +0.295] |

Before these changes (answers recorded 2026-11-29): hybrid-rerank 0.697 / 0.273 / 0.367 /
0.773, graph-local 0.629 / 0.209 / 0.305 / 0.682. The design was picked on the same 22
questions, so expect some shrinkage on new ones. Cause, seen on e001/e002 ("What does
create_agent return?"): a chunk of `agents.md` does not say which page it is from; dense
ranks that page 22nd and 27th, BM25 with the title 1st. The old tokenizer also split
`create_agent` into two common words. Not measured: the same prefix in the dense embeddings.

## Splitting the question did not raise multi-hop recall, and the labels are part of why

Multi-hop recall@5 is 0.458 for every arm, agent included (n=4). The agent does split
questions sensibly (m017: "supervisor agent build workflow", "stream intermediate steps to
UI frontend") and left 13 of 22 questions as one search. Against `hybrid-rerank` its F1 is
+0.025 [0.000, +0.065]: not shown to help. But m016 is labeled `langchain/mcp` and gets
`langchain/mcp/tools`; m017 is labeled `custom-workflow` and gets `multi-agent` and the
subagent pages. The labels date from the July corpus and name one of several valid pages,
so this set cannot judge the agent. Cost: up to 2 model calls and 4 rerank calls more per
question; a Cohere trial key allows 10 a minute.

## One-hop graph neighbours do not help as extra rerank candidates (yet)

Adding 30 graph neighbours to the rerank pool: recall -0.045 [-0.136, 0.000], F1 -0.018
[-0.069, +0.030]. Pool recall: hybrid 30 0.848, plus 30 neighbours 0.909, hybrid 60 0.917,
so a wider hybrid pool buys the same. With 5 multi-hop questions this cannot rule a graph
out; it says the graph has not earned a place in the default path.

## The golden set is too small to settle graph vs vector

Paired spread of recall@5 is about 0.31, so about 75 answerable questions are needed to see
+0.10 and about 300 to see +0.05 (80% power). Today: 22, of which 4 multi-hop, 0 aggregate.
e011's label points at a page that no longer exists.

## Extraction is a few dollars, not a week of quota

The free-tier plan is about 1,200 calls at 1,000 a day. On paid small models (OpenRouter
prices of 2026-12-25: `anthropic/claude-haiku-5.5` $0.10/$0.50 per 1M tokens,
`nvidia/nemotron-3-super-120b-a12b` $0.075/$0.40) the 4,797 chunks are an estimated $2 and
all 24,216 chunks an estimated $10 (chunk text is 1.1M and 4.9M tokens; prompt and output
sizes are assumptions). Not run; needs Alp's go.

## What the literature supports (checked 2026-12-25)

- GraphRAG-Bench (arXiv 2506.05690, ICLR 2026): plain RAG matches or beats graphs on fact
  lookup; graphs help complex reasoning and summaries (novels: 53.4 HippoRAG2 vs 42.9 RAG +
  rerank on complex reasoning). On medical text RAG + rerank has the better recall.
- Unbiased GraphRAG evaluation (2506.06331): most LLM-judge wins shrink or vanish once
  answer order and length are controlled. Do not use win rates here.
- Reliable Graph-RAG for Codebases (2601.08773): a parser-derived graph beat the
  LLM-extracted one (43 vs 38 of 45 correct) at a fraction of the cost; the LLM graph missed
  19-35% of files. Supports G6, structure first.
- LARAG (2605.07517), technical docs with author links: F1 gain over plain top-10 is
  +0.0004, so link-following alone is not a win either.
- LinearRAG (2510.10114): entity graph without relation extraction, 0 LLM tokens, beats
  HippoRAG2 on 3 multi-hop sets; its spaCy NER would likely miss code symbols.
- RAGSearch (2604.09666): agentic search narrows the dense vs graph gap, but its dense and
  graph arms search different corpora, so its multi-hop gap is not trustworthy.

## Order (approved by Alp 2026-12-25, cheapest first, cloud only)

1. Serve hybrid + rerank with title/heading context. 2. Grow and repair the golden set, add
retrieval P/R/F1 with intervals to the harness. 3. Agent loop with tools: hybrid search,
graph neighbours, text2cypher. 4. Paid extraction, kept only if `graph-entity` wins on the
multi-hop subset.
Rejected: graph as the default retriever (loses precision on lookup questions, 17 of 22
here); finishing the free-tier extraction first (no question set can show its value yet);
Microsoft-style community summaries (highest build cost, and no global questions exist).
