"""SparseRetriever adapter: BM25 keyword search, run by Qdrant next to the dense search.

The lexical half of hybrid search (Day 36): it catches the exact terms embeddings blur.
The weights are stored as sparse vectors at ingest (`sage.adapters.lexical`); this only
asks the store, and `sage.adapters.rrf.fuse` merges the two ranked lists.
"""

from sage.config import Settings
from sage.factory import make_vector_store, register_sparse_retriever
from sage.models import ScoredChunk


@register_sparse_retriever("bm25")
class Bm25Retriever:
    def __init__(self, settings: Settings):
        self.store = make_vector_store(settings)

    def search(self, query: str, k: int) -> list[ScoredChunk]:
        return self.store.search_keywords(query, k)
