"""VectorStore adapter: Qdrant, a remote server or the embedded file-backed mode.

Each point holds two vectors: the dense embedding (unnamed) and the chunk's BM25 weights
(`LEXICAL`, sparse), so one store answers both halves of hybrid search.
"""

import atexit
from collections.abc import Sequence

from qdrant_client import QdrantClient
from qdrant_client.models import (
    Distance,
    Modifier,
    PointStruct,
    ScoredPoint,
    SparseVectorParams,
    VectorParams,
)

from sage.adapters.lexical import document_vector, query_vector
from sage.config import Settings
from sage.factory import register_vector_store
from sage.models import Chunk, ScoredChunk

_DENSE = ""  # Qdrant's name for a collection's default vector
LEXICAL = "lexical"


class MissingKeywordVectors(RuntimeError):
    """The collection predates hybrid search in Qdrant: it holds dense vectors only."""


def connect(settings: Settings) -> QdrantClient:
    if settings.qdrant_url:
        return QdrantClient(url=settings.qdrant_url, api_key=settings.qdrant_api_key or None, timeout=60)
    return QdrantClient(path=settings.qdrant_path)


def payload_of(chunk: Chunk) -> dict:
    return {
        "text": chunk.text,
        "source_url": chunk.source_url,
        "title": chunk.title,
        "position": chunk.position,
        "section": chunk.section,
    }


def chunk_of(point_id: object, payload: dict) -> Chunk:
    return Chunk(
        id=str(point_id),
        text=payload["text"],
        source_url=payload["source_url"],
        title=payload["title"],
        position=payload["position"],
        section=payload.get("section", ""),
    )


def _scored(hits: Sequence[ScoredPoint]) -> list[ScoredChunk]:
    return [ScoredChunk(chunk=chunk_of(hit.id, hit.payload), score=hit.score) for hit in hits]


@register_vector_store("qdrant")
class QdrantStore:
    def __init__(self, settings: Settings):
        self.client = connect(settings)
        # Close before interpreter teardown: otherwise QdrantClient.__del__ runs after
        # sys.meta_path is gone and prints an ImportError traceback on every exit.
        atexit.register(self.client.close)
        self.collection = settings.collection

    def ensure_collection(self, dimension: int) -> None:
        if self.client.collection_exists(self.collection):
            self._require_keywords()
            return
        self.client.create_collection(
            collection_name=self.collection,
            vectors_config=VectorParams(size=dimension, distance=Distance.COSINE),
            sparse_vectors_config={LEXICAL: SparseVectorParams(modifier=Modifier.IDF)},
        )

    def upsert(self, chunks: Sequence[Chunk], vectors: Sequence[Sequence[float]]) -> None:
        points = [
            PointStruct(
                id=chunk.id,
                vector={_DENSE: list(vector), LEXICAL: document_vector(chunk)},
                payload=payload_of(chunk),
            )
            for chunk, vector in zip(chunks, vectors, strict=True)
        ]
        self.client.upsert(collection_name=self.collection, points=points)

    def search(self, vector: Sequence[float], k: int) -> list[ScoredChunk]:
        return _scored(
            self.client.query_points(self.collection, query=list(vector), limit=k).points
        )

    def search_keywords(self, query: str, k: int) -> list[ScoredChunk]:
        weights = query_vector(query)
        if not weights.indices:
            return []
        self._require_keywords()
        return _scored(
            self.client.query_points(self.collection, query=weights, using=LEXICAL, limit=k).points
        )

    def count(self) -> int:
        return self.client.count(collection_name=self.collection).count

    def _require_keywords(self) -> None:
        sparse = self.client.get_collection(self.collection).config.params.sparse_vectors
        if LEXICAL not in (sparse or {}):
            raise MissingKeywordVectors(
                f"collection {self.collection!r} has no keyword vectors: ingest it into a new "
                "collection, or copy it with `uv run python -m sage.copy_collection`"
            )
