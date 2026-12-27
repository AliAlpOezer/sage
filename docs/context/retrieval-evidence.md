---
topic: retrieval-evidence
updated: 2026-12-25
---

## Without Cohere, on free models only, `focused` gets F1 0.93 on unseen questions

Measured 2026-12-25 on 36 new questions (18 multi-hop, 12 lists, 6 broad; 24 LangChain, 12 on the
other products), labeled and frozen before the picker was finished, scored once, all six sites
searched together (`evals/runs/retrieval_new.md`):

| variant | recall / precision / F1 |
|---|---|
| baseline (dense) | 0.729 / 0.400 / 0.499 |
| hybrid (dense + BM25, merged) | 0.805 / 0.461 / 0.561 |
| **focused-open (served)** | **0.956 / 0.922 / 0.930** [0.871, 0.978] |

LangChain 0.90, other products 0.98; lists 0.90, broad 0.88, multi-hop 0.97. It returns 133 of 141
facts. A blind reviewer agreed with 95% of 144 labels (kappa 0.90).

The change came from necessity: testing used up the Cohere key's 1,000 calls for December, and
the app stopped answering. Merged search order needs 60 passages to hold the facts that Cohere's
order holds in 30 (244 of 255), and the model picks from 60 as well as it did from 30. On the 64
older questions: 0.903 with either; 0.909 when the second model is asked after the first picks
nothing (computed from stored replies, not a fresh run).

Tried on those 64 and dropped: showing 100 passages (0.884); a prompt that lets a list name
several passages (0.895: better on one list, worse on multi-hop); joining both models' picks
(0.908); a second look for what is missing (0.903, the model always says nothing is). Differences
near 0.01 are noise here, so prompt tuning has run out. The two free models pick equally well
(0.903 and 0.900).

Limit: OpenRouter allows 1,000 free calls a day on the funded account, 50 on each other one. A
question costs 3, or 4 when the second model is asked. Eval runs draw from the same allowance.

## The graph would add none of the facts `focused` still misses

Measured 2026-12-25 on the fact labels, because Alp expected the graph to win on recall. Recall
at 5 passages, tuning / held out: graph-local 0.638 / 0.594, dense 0.718 / 0.637, hybrid-rerank
0.826 / 0.801, focused-free 0.936 / 0.879. At 30 passages the graph reaches 0.871, dense 0.905.
The July page labels had shown the opposite (graph 0.629, dense 0.538).

The graph does find other things: its top 5 state a fact that hybrid-rerank's top 5 lack on 8 of
64 questions, and m124 is complete only there. But planned searches now find those too. Of 255
facts, `focused-free` returns 221. Of the 34 it misses, 26 were among its candidates and the
model did not pick them; the graph's top 30 hold none of the other 8. So more F1 has to come
from the picking step (11 of the 34 are one question, the list of 22 middleware, a102).
The candidate count is a lower bound: the held-out half was checked without planned searches.

Not covered: the graph tested is the structural one (pages, sections, links, code symbols). An
entity graph is untested, with the same 8 facts as its ceiling here. The graph's own ground is
questions no passage answers, such as "how many pages link to the persistence page" (22, one
Cypher query). a101, a103, a104, a105, a108, a109 are of that kind and still unscored.

## On free models `focused` gets F1 0.95 on the other five sites and 0.87 held out on LangChain

Measured 2026-12-25, after Alp ruled out spending credit. Same strategy, `focus_model` =
`particle-ai/particle-1:free` with `nvidia/nemotron-3.5-super-vl:free` as backup
(variant `focused-free`, now served). F1, with recall / precision for the free arm:

| variant | LangChain tuning (34) | LangChain held out (30) | other sites (48) |
|---|---|---|---|
| baseline (dense) | 0.584 | 0.538 | 0.376 |
| hybrid-rerank | 0.767 | 0.686 | 0.625 |
| focused, paid DeepSeek | 0.938 | 0.898 | not run |
| **focused-free** | **0.931** (0.936 / 0.935) | **0.872** (0.879 / 0.911) | **0.947** (0.977 / 0.932) |

The other sites: 12 new questions each on Langfuse 0.90, Neo4j 0.98, Qdrant 0.99, Ragas 0.93;
all 48 together [0.901, 0.984]. They search `tech-docs-hybrid`, all six sites at once, as the app
does, and nothing was tuned on them. Every returned passage came from the asked product's site.
`evals/runs/retrieval_sites.md`. Unjudged passages count as misses (7 there, 4 held out).

Limits: the site questions were written from randomly drawn pages, so an answer always exists
and 28 of 48 are simple lookups; expect less on vague questions. The LangChain questions still
ran on LangChain alone. Labels made as for v2; a blind reviewer agreed on 98% of 188
passages (kappa 0.97).

Free models tried for picking the passages, tuning half: particle-1 0.949, nemotron-3.5-super-vl
0.893, nemotron-3.5-lightning 0.792; both Gemma 4 models were rate-limited for everyone, and
glm-5.3, intellect-4 and flint-v1.1 returned HTTP errors. Nemotron leaves quotes unescaped in
its JSON; the passage numbers are read anyway.

## The `focused` strategy reaches F1 0.90 on held-out questions; the old setup gets 0.69

Alp's target (2026-12-25): retrieval F1 of at least 0.9 at the lowest cost. Fact-level scores
on 64 questions, `evals/runs/retrieval_dev.md` and `retrieval_test.md`:

| variant | tuning half (34) | held-out half (30): R / P / F1 | passages |
|---|---|---|---|
| baseline (dense) | 0.584 | 0.637 / 0.507 / 0.538 | 5.0 |
| hybrid-rerank (served before) | 0.767 | 0.801 / 0.660 / 0.686 | 5.0 |
| hybrid-rerank-v5 (only a newer reranker) | 0.838 | 0.797 / 0.727 / 0.732 | 5.0 |
| **focused (served now)** | **0.938** | **0.904 / 0.946 / 0.898** | 2.9 |

Held-out F1 0.898 [0.828, 0.958]; gain over the old setup +0.212 [+0.121, +0.311]. So the
target is met within the error of 30 questions, not proven. By kind, held out: multi-hop 0.93
(n=23), broad questions 0.82 (n=4), lists 0.75 (n=3). The first run gave 0.894; four returned
passages had never been labeled, a blind reviewer judged them and one was right.

What it does: a small model adds up to 3 searches, dense and keyword search run for each,
Cohere v5 reranks the union, and the model names the one passage that states each piece of
information the answer needs. Only those are returned. What moved the tuning half: selection
instead of a fixed five +0.05, the added searches +0.04 (facts present among the candidates
0.950 -> 0.997), the prompt +0.015. Turning the model's reasoning off changed nothing
measurable and cut 10 s to under 2.

**The old 0.47 was largely the labels.** The same retrieval scores 0.470 on the July page
labels and 0.767 on the fact labels. On those old labels `focused` gets 0.551: they name one
page where several state the answer, so they cannot reach 0.9.

Cost: about $0.001 a question (DeepSeek V4.1 Flash through OpenRouter) plus one Cohere call.
The Cohere trial key allows 1,000 calls a month and 10 a minute; past that the app fails. The
free chat models were rate-limited upstream or offline when tried, so they cannot serve this.

Next, if more is wanted: list and broad questions. They need new questions first, because the
held-out half has now been looked at.

## How the labels were made, and how far to trust them

Alp delegated labeling to Claude on 2026-12-25. For each question: the facts a complete answer
needs, and every passage that states one, from a pool of dense, keyword and graph results
(about 56 passages a question) plus searches of the whole snapshot. A second, stronger model
re-judged 180 passages blind: 97% agreement on relevant or not, kappa 0.94. The halves and the
rules were fixed before any score. No model in sage saw the labels, and none is a Claude model.
Limits: no human has checked them; choosing the facts of a broad question is a judgment call.
a101, a103, a104, a105, a108, a109 ask about the documentation's structure and are not scored.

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
| graph-local (AuraDB) | 0.629 | 0.209 | 0.305 | 0.682 | +0.006 [-0.096, +0.095] |
| agent-graph (graph tools added) | 0.720 | 0.400 | 0.493 | 0.818 | +0.194 [+0.101, +0.295] |

Before these changes (answers recorded 2026-11-29): hybrid-rerank 0.697 / 0.273 / 0.367 /
0.773, graph-local 0.629 / 0.209 / 0.305 / 0.682. The design was picked on the same 22
questions, so expect some shrinkage on new ones. Cause, seen on e001/e002 ("What does
create_agent return?"): a chunk of `agents.md` does not say which page it is from; dense
ranks that page 22nd and 27th, BM25 with the title 1st. The old tokenizer also split
`create_agent` into two common words. Not measured: the same prefix in the dense embeddings.

## Splitting the question did not raise multi-hop recall, and the labels are part of why

Multi-hop recall@5 is 0.458 for every vector and agent arm (n=4). The agent does split
questions sensibly (m017: "supervisor agent build workflow", "stream intermediate steps to
UI frontend") and left 13 of 22 questions as one search. Against `hybrid-rerank` its F1 is
+0.025 [0.000, +0.065]: not shown to help. But m016 is labeled `langchain/mcp` and gets
`langchain/mcp/tools`; m017 is labeled `custom-workflow` and gets `multi-agent` and the
subagent pages. The labels date from the July corpus and name one of several valid pages,
so this set cannot judge the agent. Cost: up to 2 model calls and 4 rerank calls more per
question; a Cohere trial key allows 10 a minute.

## The graph finds some pages hybrid misses, but the agent rarely asks it

Measured on AuraDB, 2026-12-25. `graph-local` alone has the best multi-hop recall (0.583
against 0.458, n=4) and finds a labeled page `hybrid-rerank` misses on e007, m006 and m016.
Keeping both lists (10 chunks) would give recall 0.803 against 0.742 at 5 chunks; part of
that is only the longer list. Giving the agent the graph tools changed 2 of 22 questions:
h002 gained (recall 0 to 0.5), e001 lost its page (1 to 0) in a run where a `text2cypher` result, which
has no page URL, took one of the 5 slots. The agent mostly chose `vector`. Too few questions
to call either way; next to try after the v2 labels: always run `graph-local` once beside
the first search, and keep query rows out of the passage ranking.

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
