# Scorecard — rerank-cohere
_Day-37 precision stage: retrieve 30 -> Cohere Rerank v2 -> keep top_k_
Run: 2026-11-29  ·  scored 35/36 triples  ·  generator `nvidia/nemotron-3.5-super-vl:free`  ·  judge `nvidia/nemotron-3.5-super-vl:free`

Config: strategy=`vector` chunker=`recursive` top_k=5 assembly=`edges` reranker=`cohere` retrieve_k=30 collection=`langchain-2026-11-16` snapshot=`langchain-2026-11-16`

## Answerable questions (n=22)

| metric | stage | mean | unscored |
|---|---|---|---|
| faithfulness | generation | 0.940 | 0 |
| answer_relevancy | generation | 0.791 | 0 |
| llm_context_precision_with_reference | retrieval | 0.797 | 0 |
| context_recall | retrieval | 0.768 | 0 |

**Weakest: `context_recall` (0.768, retrieval).**

Labeled source page retrieved (no judge involved): 16/22 (0.727); missed: e002, e003, e005, e011, h002, m017.

## Unanswerable questions (n=13)

Correctly declined: 13/13 (1.000); unscored: 0.
