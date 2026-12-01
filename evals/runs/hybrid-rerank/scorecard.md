# Scorecard — hybrid-rerank
_what the app serves: dense + BM25 -> RRF -> Cohere Rerank -> keep top_k_
Run: 2026-12-01  ·  scored 36/36 triples  ·  generator `nvidia/nemotron-3.5-super-vl:free`  ·  judge `nvidia/nemotron-3.5-super-vl:free`

Config: strategy=`vector` chunker=`recursive` top_k=5 assembly=`edges` reranker=`cohere` retrieve_k=30 collection=`langchain-2026-11-16` snapshot=`langchain-2026-11-16`

## Answerable questions (n=22)

| metric | stage | mean | unscored |
|---|---|---|---|
| faithfulness | generation | 0.937 | 0 |
| answer_relevancy | generation | 0.802 | 0 |
| llm_context_precision_with_reference | retrieval | 0.899 | 0 |
| context_recall | retrieval | 0.776 | 0 |

**Weakest: `context_recall` (0.776, retrieval).**

Labeled source page retrieved (no judge involved): 17/22 (0.773); missed: e002, e003, e011, h002, m017.

## Unanswerable questions (n=14)

Correctly declined: 14/14 (1.000); unscored: 0.
