"""RetrievalStrategy adapter: `focused`, search wide, then keep only what states the answer.

1. A small model writes up to `focus_queries` searches to run beside the question: the answer
   worded as the documentation would word it, and the parts another page would cover.
2. Every query runs dense and keyword search. The lists are merged with Reciprocal Rank Fusion
   and, if a reranker is set and answers, reranked against the question.
3. The model lists the pieces of information the answer needs and names the one passage that
   states each. Only those come back, so `k` is a ceiling here, not a target.

Nothing busy, offline or confused loses the question. Without a plan the question is searched
alone, without a reranker the merged order stands, and when the first model picks nothing the
next one in `focus_model` is asked before the best few passages are returned as they are.
"""

import asyncio
import logging
import re
from collections.abc import Sequence
from dataclasses import replace

import httpx

from sage.adapters.model_json import first_object
from sage.adapters.rrf import fuse
from sage.config import Settings
from sage.factory import (
    make_chat_model,
    make_embedder,
    make_reranker,
    make_sparse_retriever,
    make_vector_store,
    register_strategy,
)
from sage.models import ScoredChunk
from sage.ports import EmptyCompletion, EmptyIndex, ModelQuotaExhausted

log = logging.getLogger(__name__)

# Candidates per added query; the question itself gets `retrieve_k`.
_ADDED_K = 20
# Passages the model chooses from. Search alone needs 60 to hold the facts a reranker puts in 30.
_CHOICES = 60
_WITHOUT_SELECTION = 3

_NO_HELP = (ValueError, EmptyCompletion, ModelQuotaExhausted, httpx.HTTPError)

_PLAN = """\
You write search queries for a technical documentation search engine that combines keyword and semantic search.

Given a question, write up to {limit} queries that together find the passages a complete answer needs. The question itself is always searched too, so do not repeat it. Useful queries are: a short statement worded the way the documentation would state the answer; a query for a part of the question that a different page would cover; a query for a requirement or follow-up step the question implies. Keep names of functions, classes and parameters exactly as written. Do not invent names.

Reply with JSON only: {{"queries": ["...", "..."]}}"""

_SELECT = """\
You choose which documentation passages an answer will be written from.

First list the separate pieces of information that a complete, correct answer to exactly this question must contain. Cover every part of the question. For a "how do you" question that is each step the reader has to take, including anything without which it does not work (a required argument, a checkpointer, an ID) and how the result is read or the run continued. For a list question, one piece per item. For a definition, what it is and does. For a comparison, each side. Leave out background, alternatives, tips, limits and examples: if a correct answer could omit it, it is not a piece.

Then, for each piece, name the one passage that states it most directly.

Rules:
- A passage counts only if a reader who saw that passage alone could state the piece from it. Code counts when it shows it plainly. Being on the topic, linking to it or merely using a term does not count.
- Prefer a passage that states several pieces at once, and use it for each of those pieces.
- If no passage states a piece, its passage is null.

Reply with JSON only: {"needs": [{"info": "...", "passage": 3}]}"""


def parse_queries(reply: str, limit: int) -> list[str]:
    queries = first_object(reply).get("queries")
    if not isinstance(queries, list):
        raise ValueError('the reply has no "queries" list')  # noqa: TRY004 - a bad reply, not a bad call
    return [q.strip() for q in queries if isinstance(q, str) and q.strip()][:limit]


def parse_selection(reply: str, choices: int) -> list[int]:
    """Indexes of the chosen passages, in the order of the pieces they state."""
    try:
        needs = first_object(reply).get("needs")
    except ValueError:
        # Small models leave quotes unescaped in "info"; the numbers are still readable.
        numbers = [int(n) for n in re.findall(r'"passage"\s*:\s*(\d+)', reply)]
        if not numbers:
            raise
    else:
        if not isinstance(needs, list):
            raise ValueError('the reply has no "needs" list')  # noqa: TRY004 - a bad reply, not a bad call
        numbers = [need.get("passage") for need in needs if isinstance(need, dict)]
    return list(dict.fromkeys(n - 1 for n in numbers if type(n) is int and 1 <= n <= choices))


@register_strategy("focused")
class FocusedStrategy:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.embedder = make_embedder(settings)
        self.store = make_vector_store(settings)
        self.sparse = (
            make_sparse_retriever(settings) if settings.sparse_retriever != "none" else None
        )
        self.reranker = make_reranker(settings)
        names = [name.strip() for name in settings.resolved_focus_model.split(",")]
        # Each model with the others as its backups; the next is asked when one picks nothing.
        self.models = [
            make_chat_model(
                replace(
                    settings,
                    generation_model=name,
                    generation_backups=tuple(other for other in names if other != name),
                    generation_reasoning=False,
                    generation_temperature=0.0,
                )
            )
            for name in names
        ]

    def retrieve(self, question: str, k: int) -> list[ScoredChunk]:
        if self.store.count() == 0:
            raise EmptyIndex("vector store is empty - run: uv run python -m sage.ingest")
        found = self._candidates([question, *self._plan(question)])
        return self._select(question, self._ranked(question, found)[:_CHOICES])[:k]

    def _plan(self, question: str) -> list[str]:
        limit = self.settings.focus_queries
        if limit == 0:
            return []
        try:
            reply = self.models[0].complete(_PLAN.format(limit=limit), f"Question: {question}")
            queries = parse_queries(reply, limit)
        except _NO_HELP as exc:
            log.warning("searching the question alone, no plan: %s", exc)
            return []
        log.info("focused searches: %s", queries)
        return queries

    def _candidates(self, queries: Sequence[str]) -> list[ScoredChunk]:
        """Every chunk any query finds, once; those that rank high in several lists first."""
        vectors = asyncio.run(self.embedder.embed(queries))
        lists: list[Sequence[ScoredChunk]] = []
        for position, (query, vector) in enumerate(zip(queries, vectors, strict=True)):
            depth = _ADDED_K if position else self.settings.retrieve_k
            lists.append(self.store.search(vector, depth))
            if self.sparse:
                lists.append(self.sparse.search(query, depth))
        chunks = {hit.chunk.id: hit.chunk for hits in lists for hit in hits}
        merged = fuse([[hit.chunk.id for hit in hits] for hits in lists])
        return [ScoredChunk(chunk=chunks[chunk_id], score=score) for chunk_id, score in merged]

    def _ranked(self, question: str, found: Sequence[ScoredChunk]) -> Sequence[ScoredChunk]:
        try:
            return self.reranker.rerank(question, found)
        except _NO_HELP as exc:
            log.warning("keeping the merged search order, no reranker: %s", exc)
            return found

    def _select(self, question: str, ranked: Sequence[ScoredChunk]) -> list[ScoredChunk]:
        passages = "\n\n".join(f"[{n}] {hit.chunk.situated}" for n, hit in enumerate(ranked, 1))
        for model in self.models:
            try:
                reply = model.complete(_SELECT, f"Question: {question}\n\n{passages}")
                chosen = parse_selection(reply, len(ranked))
            except _NO_HELP as exc:
                log.warning("no selection: %s", exc)
                continue
            if chosen:
                return [ranked[i] for i in chosen]
        log.warning("no model selected a passage, keeping the first %d", _WITHOUT_SELECTION)
        return list(ranked[:_WITHOUT_SELECTION])
