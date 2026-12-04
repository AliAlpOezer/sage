"""RetrievalStrategy adapter: the Qdrant-backed retrieval flow, as one strategy.

Dense search, then optionally BM25 fused with it by RRF (`sparse_retriever`), then
the reranker (`reranker`, passthrough when "none"). The baseline, hybrid, rerank and
hybrid-rerank eval variants are all this one strategy under different settings; the
graph strategies are its siblings and never call it (see `docs/context/graph.md`).
"""

import asyncio

from sage.adapters.rrf import fuse
from sage.config import Settings
from sage.factory import (
    make_embedder,
    make_reranker,
    make_sparse_retriever,
    make_tracer,
    make_vector_store,
    register_strategy,
)
from sage.models import ScoredChunk, trace_view
from sage.ports import EmptyIndex


@register_strategy("vector")
class VectorStrategy:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.embedder = make_embedder(settings)
        self.store = make_vector_store(settings)
        self.reranker = make_reranker(settings)
        self.tracer = make_tracer(settings)

    def retrieve(self, question: str, k: int) -> list[ScoredChunk]:
        settings, tracer = self.settings, self.tracer
        if self.store.count() == 0:
            raise EmptyIndex("vector store is empty - run: uv run python -m sage.ingest")

        with tracer.observe(
            "embed-question", kind="embedding", model=settings.embedding_model, input=question
        ) as step:
            query_vector = asyncio.run(self.embedder.embed([question]))[0]
            step.update(output={"dimension": len(query_vector)})
        # With a reranker and/or sparse retriever active, fetch a wide candidate set
        # (retrieve_k) so fusion and the cross-encoder have a real pool to select
        # from; with both "none" the widen is a no-op.
        widen = settings.reranker != "none" or settings.sparse_retriever != "none"
        fetch_k = max(k, settings.retrieve_k) if widen else k
        with tracer.observe(
            "dense-search", kind="retriever", input={"k": fetch_k, "collection": settings.collection}
        ) as step:
            dense_hits = self.store.search(query_vector, fetch_k)
            step.update(output=trace_view(dense_hits))

        if settings.sparse_retriever != "none":
            # Day-36 hybrid search: a second, lexical ranked list fused with the
            # dense one by Reciprocal Rank Fusion (`fuse`, the hand-written drill).
            with tracer.observe(
                "sparse-search",
                kind="retriever",
                input={"query": question, "k": fetch_k},
                metadata={"retriever": settings.sparse_retriever},
            ) as step:
                sparse_hits = make_sparse_retriever(settings).search(question, fetch_k)
                step.update(output=trace_view(sparse_hits))
            with tracer.observe("rrf-fuse") as step:
                by_id = {sc.chunk.id: sc.chunk for sc in (*dense_hits, *sparse_hits)}
                fused = fuse(
                    [
                        [sc.chunk.id for sc in dense_hits],
                        [sc.chunk.id for sc in sparse_hits],
                    ]
                )
                hits = [ScoredChunk(chunk=by_id[doc_id], score=score) for doc_id, score in fused]
                step.update(output=trace_view(hits))
        else:
            hits = dense_hits

        if settings.reranker == "none":
            return hits[:k]
        with tracer.observe(
            "rerank", input={"candidates": len(hits), "k": k}, metadata={"reranker": settings.reranker}
        ) as step:
            reranked = self.reranker.rerank(question, hits)[:k]
            step.update(output=trace_view(reranked))
        return reranked
