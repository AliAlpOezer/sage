from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from sage.adapters import qdrant_store
from sage.adapters.chunkers import RecursiveChunker
from sage.adapters.qdrant_store import QdrantStore
from sage.adapters.rerank import _situated
from sage.config import Settings
from sage.copy_collection import copy
from sage.models import Chunk, Page
from sage.sections import with_sections, with_sections_by_page

PAGE = Page(
    url="https://x/agents.md",
    title="Agents",
    markdown=(
        "Intro line.\n\n# Agents\n\nAbout agents.\n\n## Tools\n\n"
        "```python\n# not a heading\nx = 1\n```\n\nAfter the code.\n\n"
        "### Errors\n\nHandle them.\n\n## Memory\n\nStored.\n"
    ),
)


def _chunks(page: Page = PAGE, max_chars: int = 1800) -> list[Chunk]:
    return RecursiveChunker(Settings(chunk_max_chars=max_chars, chunk_overlap_chars=0)).chunk(page)


def _paths(chunks: list[Chunk]) -> dict[str, str]:
    return {chunk.text.splitlines()[0]: chunk.section for chunk in chunks}


def test_each_chunk_gets_its_heading_path():
    paths = _paths(with_sections(_chunks()))
    assert paths["Intro line."] == ""
    assert paths["# Agents"] == "Agents"
    assert paths["### Errors"] == "Agents > Tools > Errors"
    assert paths["## Memory"] == "Agents > Memory"


def test_a_comment_in_code_is_not_a_heading():
    assert _paths(with_sections(_chunks()))["# not a heading"] == "Agents > Tools"


def test_sections_leave_ids_and_texts_alone():
    chunks = _chunks()
    assert [(c.id, c.text) for c in with_sections(chunks)] == [(c.id, c.text) for c in chunks]


def test_pages_in_any_order_are_kept_apart():
    other = Page(url="https://x/b.md", title="B", markdown="plain text without a heading")
    mixed = [*reversed(_chunks()), *_chunks(other)]
    found = {c.text: c.section for c in with_sections_by_page(mixed)}
    assert found["plain text without a heading"] == ""
    assert found["## Memory\n\nStored."] == "Agents > Memory"


def test_no_chunks():
    assert with_sections([]) == []


def test_reranker_text_names_the_page_and_section():
    chunk = Chunk("i", "Handle them.", "u", "Agents", 0, "Agents > Errors")
    assert _situated(chunk) == "Agents > Agents > Errors\nHandle them."


def test_copy_adds_sections_and_keywords_to_an_older_collection(monkeypatch):
    source = QdrantClient(":memory:")
    source.create_collection("old", vectors_config=VectorParams(size=2, distance=Distance.COSINE))
    old = ("text", "source_url", "title", "position")
    source.upsert(
        "old",
        [
            PointStruct(id=c.id, vector=[0.6, 0.8], payload={k: getattr(c, k) for k in old})
            for c in _chunks()
        ],
    )
    monkeypatch.setattr(qdrant_store, "connect", lambda settings: QdrantClient(":memory:"))
    target = QdrantStore(Settings(collection="new"))

    assert copy(source, "old", target) == target.count() == len(_chunks())
    assert target.search_keywords("errors", 1)[0].chunk.section == "Agents > Tools > Errors"
    assert target.search([0.6, 0.8], 1)[0].score > 0.999
