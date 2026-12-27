"""Keyword search end to end against Qdrant's in-memory mode."""

import pytest
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, VectorParams

from sage.adapters import bm25_store, qdrant_store
from sage.adapters.lexical import document_vector, tokenize
from sage.adapters.qdrant_store import MissingKeywordVectors, QdrantStore
from sage.config import Settings
from sage.models import Chunk


def _chunk(text: str, *, title: str = "T", url: str = "https://x/p.md", position: int = 0) -> Chunk:
    return Chunk(Chunk.make_id(url, text), text, url, title, position)


@pytest.fixture
def store(monkeypatch) -> QdrantStore:
    monkeypatch.setattr(qdrant_store, "connect", lambda settings: QdrantClient(":memory:"))
    return QdrantStore(Settings(collection="c"))


@pytest.fixture
def search(monkeypatch, store):
    monkeypatch.setattr(bm25_store, "make_vector_store", lambda settings: store)
    retriever = bm25_store.Bm25Retriever(Settings())

    def fill_and_search(chunks: list[Chunk], query: str, k: int) -> list[Chunk]:
        store.ensure_collection(dimension=2)
        store.upsert(chunks, [[1.0, 0.0]] * len(chunks))
        return [hit.chunk for hit in retriever.search(query, k)]

    return fill_and_search


def test_ranks_exact_keyword_match_first(search):
    match = _chunk("qdrant vector database search")
    assert search([_chunk("banana bread recipe"), match], "qdrant vector search", 2) == [match]


def test_respects_k(search):
    chunks = [_chunk(f"term{i} shared word", position=i) for i in range(5)]
    assert len(search(chunks, "shared word", 2)) == 2


def test_an_identifier_beats_its_words_apart(search):
    named = _chunk("Call create_agent with a model.")
    apart = _chunk("Create a model. An agent can create an agent.")
    assert search([apart, named], "create_agent", 2)[0] == named


def test_the_page_title_is_searchable(search):
    titled = _chunk("Pass it to the constructor.", title="Checkpointers", url="https://x/a.md")
    other = _chunk("Pass it to the function.", title="Tools", url="https://x/b.md")
    assert search([other, titled], "checkpointers", 2) == [titled]


def test_a_question_without_words_finds_nothing(search):
    assert search([_chunk("text")], "???", 5) == []


def test_stored_chunk_comes_back_whole(search):
    chunk = Chunk("6f9619ff-8b86-d011-b42d-00c04fc964ff", "hello", "https://x/p.md", "T", 3, "A > B")
    assert search([chunk], "hello", 1) == [chunk]


def test_a_dense_only_collection_is_refused(store):
    store.client.create_collection("c", vectors_config=VectorParams(size=2, distance=Distance.COSINE))
    with pytest.raises(MissingKeywordVectors, match="copy_collection"):
        store.search_keywords("hello", 1)
    with pytest.raises(MissingKeywordVectors):
        store.ensure_collection(dimension=2)


def test_tokenize_keeps_identifiers_whole_and_in_parts():
    assert tokenize("Use `create_agent()`, v1.") == ["use", "create", "agent", "create_agent", "v1"]


def test_document_weights_do_not_depend_on_other_chunks():
    vector = document_vector(_chunk("agent agent tool"))
    assert len(vector.indices) == len(set(vector.indices))
    assert max(vector.values) < 2.5  # frequency is damped: bounded by k1 + 1
