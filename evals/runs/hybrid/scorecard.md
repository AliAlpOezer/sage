# Scorecard — hybrid
_Day-36: dense + BM25 -> RRF fusion (targets context_recall)_
Run: 2026-11-29  ·  scored 36/36 triples  ·  generator `nvidia/nemotron-3.5-super-vl:free`  ·  judge `nvidia/nemotron-3.5-super-vl:free`

Config: strategy=`vector` chunker=`recursive` top_k=5 assembly=`edges` reranker=`none` collection=`langchain-2026-11-16` snapshot=`langchain-2026-11-16`

## Answerable questions (n=22)

| metric | stage | mean | unscored |
|---|---|---|---|
| faithfulness | generation | 0.944 | 0 |
| answer_relevancy | generation | 0.699 | 0 |
| llm_context_precision_with_reference | retrieval | 0.742 | 0 |
| context_recall | retrieval | 0.568 | 0 |

**Weakest: `context_recall` (0.568, retrieval).**

Labeled source page retrieved (no judge involved): 15/22 (0.682); missed: e001, e002, e005, e011, e014, h002, m017.

## Unanswerable questions (n=14)

Correctly declined: 14/14 (1.000); unscored: 0.
