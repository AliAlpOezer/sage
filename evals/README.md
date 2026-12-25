# Sage evals

How Sage proves a change helped instead of vibing it. Everything here is measured
against the **naive RAG baseline** with a hand-labeled eval set and four RAGAS metrics.

## The pieces

| File | What it is |
|---|---|
| `candidates_v1.jsonl` | 90 AI-drafted candidate questions (empty `ground_truth`) — the raw material |
| `ragset_v1.worksheet.md` | Fillable worksheet: each candidate + real source excerpts + an `A[id]:` line |
| `ragset_v1.jsonl` | **The eval set** — hand-labeled triples (built from the worksheet). Not AI-generated. |
| `scorecard_baseline.md` | Day-31 baseline numbers (means + worst 5). The longitudinal record. |
| `runs/<name>/` | Per-variant run: `answers.jsonl` (cache), `scorecard.md`, `details.csv` |
| `runs/index.jsonl` | Append-only history — one row per scored run |
| `runs/compare.md` | Latest run of every variant, delta vs baseline |

## 1. Retrieval: facts, not pages

`facts_v2.jsonl` holds 64 questions, each with the facts a complete answer needs and every
passage that states one. Claude labeled them on 2026-12-25 (Alp's decision); a blind second
reviewer agreed on 97% of 180 passages. Recall is the share of facts covered, precision the
share of returned passages that state one.

```bash
uv run python -m sage.evals.harness retrieval hybrid-rerank focused            # tuning half
uv run python -m sage.evals.harness retrieval hybrid-rerank focused --split test
```

`facts_sites.jsonl` adds 48 questions about Langfuse, Neo4j, Qdrant and Ragas, labeled the same
way. `--split sites` scores them on the collection the app serves, all six sites at once.
`facts_new.jsonl` (`--split new`) holds 36 harder ones over all products: lists, broad questions
and questions with several parts.

Tune on the default half only. The 30 held-out questions were scored on 2026-12-25; a design
chosen after looking at them needs new ones.

## The v1 set (answers written by Alp)

`ragset_v1.jsonl` is what the RAGAS scorecards below use: 22 answerable questions and 14 that
the documentation does not answer. For those the right answer is a refusal. The v2 worksheet
(`label_helper`, `build_ragset`) is superseded by `facts_v2.jsonl`.

## 2. Baseline scorecard (Day 31)

```bash
uv run python -m sage.evals.scorecard                 # generate answers + score
uv run python -m sage.evals.scorecard --phase score   # re-score cached answers only
```

Then **hand-audit ~20% of the judge verdicts** against `scorecard_baseline_details.csv`
— the judge is a model too; without a human agreement check the scorecard drifts silently.

## 3. Change a knob → measure it (Day 32/33 harness)

```bash
uv run python -m sage.evals.harness list              # see the variants
uv run python -m sage.evals.harness run assembly-naive # generate + score a variant
uv run python -m sage.evals.harness ingest chunk-fixed # chunker variants re-index first
uv run python -m sage.evals.harness run chunk-fixed
uv run python -m sage.evals.harness compare           # -> runs/compare.md
```

Query-time knobs (`top_k`, `assembly_order`) reuse the baseline collection — cheap.
Chunker variants re-index into their own Qdrant collection (`ingest` first) — costs
embedding $.

## How to read a scorecard

Four metrics, all **higher-is-better (0–1)**. Which metric moves tells you *which
stage* to fix:

| metric | stage | a low score means |
|---|---|---|
| faithfulness | generation | answer isn't grounded in the retrieved context (hallucination) |
| answer_relevancy | generation | answer wanders off the question |
| context_precision | retrieval | retrieved junk alongside the good chunk |
| context_recall | retrieval | the needed chunk wasn't retrieved at all |

Rule of thumb: **retrieval metrics low + faithfulness OK** → the retriever is the
problem (chunking, top_k, reranking). **Generation metrics low + retrieval OK** →
prompt/model/assembly. Accept a knob only when its delta vs baseline is positive on
the metric you were targeting and not negative elsewhere.
