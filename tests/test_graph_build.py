import asyncio
import json
from dataclasses import replace

import pytest

from sage import snapshot
from sage.adapters.chunkers import RecursiveChunker
from sage.config import Settings
from sage.graph.build import IncompleteExtraction, build, build_extracted
from sage.graph.extract import PROMPT_VERSION, Record, corpus_chunks, text_hash
from sage.graph.schema import (
    BUILD,
    CHUNK,
    EMBEDDING,
    EMBEDDING_MODEL,
    ENTITY,
    EXTRACTED,
    PAGE,
    PASSAGE,
    PROVENANCE,
    STRUCTURAL,
    SYMBOL,
)
from sage.ports import GraphStore
from sage.sources import SOURCES

AGENTS_URL = "https://docs.langchain.com/oss/python/langchain/agents.md"
TOOLS_URL = "https://docs.langchain.com/oss/python/langchain/tools.md"
AGENTS_MD = (
    "# Agents\n\nUse `create_agent` with "
    "[tools](https://docs.langchain.com/oss/python/langchain/tools).\n\n## Loop\n\nThe loop.\n"
)
TOOLS_MD = "# Tools\n\n`ToolMessage` carries a result.\n"


class InMemoryGraphStore:
    """A GraphStore that keeps what it is given; `read` is not needed by the builder."""

    def __init__(self):
        self.nodes: dict[tuple[str, str], dict] = {}
        self.edges: dict[tuple[str, str, str, str, str], dict] = {}
        self.namespaces: dict[tuple[str, str], str] = {}
        self.vector_dimensions: dict[str, int] = {}
        self.constraints = False

    def ensure_constraints(self):
        self.constraints = True

    def ensure_vector_index(self, node_type, dimension):
        assert self.vector_dimensions.get(node_type.label, dimension) == dimension
        self.vector_dimensions[node_type.label] = dimension

    def keys(self, node_type, where):
        return {
            key
            for (label, key), props in self.nodes.items()
            if label == node_type.label and all(props.get(k) == v for k, v in where.items())
        }

    def merge_nodes(self, nodes, build_id):
        assert self.constraints, "constraints must exist before the first merge"
        for node in nodes:
            stored = self.nodes.setdefault((node.type.label, node.key), {})
            stored.update(node.props, build_id=build_id)
            self.namespaces[(node.type.label, node.key)] = node.type.namespace

    def merge_edges(self, edges, build_id):
        for edge in edges:
            source = (edge.type.source.label, edge.source)
            target = (edge.type.target.label, edge.target)
            assert source in self.nodes and target in self.nodes, f"dangling {edge.type.type} edge"
            self.edges.setdefault((edge.type.type, *source, *target), {}).update(edge.props, build_id=build_id)

    def prune(self, namespace, build_id):
        stale_nodes = [
            k for k, props in self.nodes.items() if self.namespaces[k] == namespace and props["build_id"] != build_id
        ]
        for key in stale_nodes:
            del self.nodes[key]
        stale_edges = [
            k
            for k, props in self.edges.items()
            if k[1:3] not in self.nodes
            or k[3:5] not in self.nodes
            or (
                props["build_id"] != build_id
                and self.namespaces[k[1:3]] == namespace == self.namespaces[k[3:5]]
            )
        ]
        for key in stale_edges:
            del self.edges[key]
        return len(stale_nodes) + len(stale_edges)

    def read(self, cypher, params=None):
        raise NotImplementedError

    def content(self):
        """Everything stored, minus the per-run stamps."""
        volatile = {"build_id", "built_at"}

        def strip(props):
            return {k: v for k, v in props.items() if k not in volatile}

        return (
            {k: strip(v) for k, v in self.nodes.items()},
            {k: strip(v) for k, v in self.edges.items()},
        )


class CountingEmbedder:
    def __init__(self, fail: bool = False):
        self.texts: list[str] = []
        self.fail = fail

    async def embed(self, texts):
        if self.fail:
            raise ConnectionError("quota")
        self.texts += texts
        return [[float(len(t)), 1.0] for t in texts]


def _write_snapshot(root, name: str, pages: dict[str, str]) -> None:
    entries = tuple(
        snapshot.SnapshotPage(url=url, source="langchain", sha256=snapshot._sha256(raw))
        for url, raw in pages.items()
    )
    for url, raw in pages.items():
        file = snapshot._content_file(name, url)
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(raw, encoding="utf-8")
    body = {
        "name": name,
        "id": snapshot.snapshot_id(entries),
        "created": "2026-11-16",
        "pages": [vars(e) for e in entries],
    }
    snapshot.MANIFEST_DIR.mkdir(parents=True, exist_ok=True)
    (snapshot.MANIFEST_DIR / f"{name}.json").write_text(json.dumps(body), encoding="utf-8")


@pytest.fixture
def snapshots(tmp_path, monkeypatch):
    monkeypatch.setattr(snapshot, "MANIFEST_DIR", tmp_path / "manifests")
    monkeypatch.setattr(snapshot, "CONTENT_DIR", tmp_path / "content")
    _write_snapshot(tmp_path, "two-pages", {AGENTS_URL: AGENTS_MD, TOOLS_URL: TOOLS_MD})
    _write_snapshot(tmp_path, "agents-only", {AGENTS_URL: AGENTS_MD})
    return tmp_path


def _settings(name: str = "two-pages") -> Settings:
    return Settings(snapshot=name, embedding_model="test-embedder")


def _build(store, settings=None, embedder=None, build_id="b1"):
    settings = settings or _settings()
    embedder = embedder or CountingEmbedder()
    return asyncio.run(build(settings, store, RecursiveChunker(settings), embedder, build_id))


def test_the_fake_satisfies_the_port():
    assert isinstance(InMemoryGraphStore(), GraphStore)


def test_build_writes_the_structure_with_embeddings_and_provenance(snapshots):
    store = InMemoryGraphStore()

    counts = _build(store)

    chunks = [props for (label, _), props in store.nodes.items() if label == CHUNK.label]
    assert counts["chunks"] == len(chunks) == counts["embedded"]
    assert all(c[EMBEDDING] == [float(len(c["text"])), 1.0] for c in chunks)
    assert all(c[EMBEDDING_MODEL] == "test-embedder" for c in chunks)
    assert store.vector_dimensions == {"Chunk": 2}
    assert (PAGE.label, TOOLS_URL) in store.nodes and (SYMBOL.label, "ToolMessage") in store.nodes
    assert ("LINKS_TO", PAGE.label, AGENTS_URL, PAGE.label, TOOLS_URL) in store.edges
    record = store.nodes[(BUILD.label, STRUCTURAL)]
    assert record["snapshot"] == "two-pages"
    assert record["snapshot_id"] == snapshot.read_manifest("two-pages").id


def test_two_builds_of_one_snapshot_leave_the_same_graph(snapshots):
    store = InMemoryGraphStore()
    _build(store, build_id="b1")
    first = store.content()

    counts = _build(store, build_id="b2")

    assert store.content() == first
    assert counts["pruned"] == 0
    assert {props["build_id"] for props in (*store.nodes.values(), *store.edges.values())} == {"b2"}


def test_a_rebuild_does_not_embed_chunks_again(snapshots):
    store = InMemoryGraphStore()
    _build(store, build_id="b1")
    embedder = CountingEmbedder()

    counts = _build(store, embedder=embedder, build_id="b2")

    assert embedder.texts == []
    assert counts["embedded"] == 0
    assert all(EMBEDDING in props for (label, _), props in store.nodes.items() if label == CHUNK.label)


def test_another_embedding_model_embeds_everything_again(snapshots):
    store = InMemoryGraphStore()
    _build(store, build_id="b1")

    counts = _build(store, settings=replace(_settings(), embedding_model="other"), build_id="b2")

    assert counts["embedded"] == counts["chunks"]


def test_a_build_from_a_smaller_snapshot_prunes_what_is_gone(snapshots):
    store = InMemoryGraphStore()
    _build(store, build_id="b1")

    counts = _build(store, settings=_settings("agents-only"), build_id="b2")

    fresh = InMemoryGraphStore()
    _build(fresh, settings=_settings("agents-only"), build_id="b2")
    assert counts["pruned"] > 0
    assert store.content() == fresh.content()
    assert (PAGE.label, TOOLS_URL) not in store.nodes


def test_a_failed_build_prunes_nothing(snapshots):
    store = InMemoryGraphStore()
    _build(store, build_id="b1")
    before = set(store.nodes)

    with pytest.raises(ConnectionError):
        _build(
            store,
            settings=replace(_settings("agents-only"), embedding_model="other"),
            embedder=CountingEmbedder(fail=True),
            build_id="b2",
        )

    assert set(store.nodes) == before


def test_build_refuses_a_live_crawl(snapshots):
    with pytest.raises(ValueError, match="frozen snapshot"):
        _build(InMemoryGraphStore(), settings=Settings())


def test_snapshot_pages_are_cleaned_like_a_live_crawl(snapshots):
    pages = snapshot.load_snapshot("two-pages")

    assert [(p.url, p.title) for p in pages] == [(AGENTS_URL, "Agents"), (TOOLS_URL, "Tools")]
    assert pages[0].markdown == SOURCES["langchain"].clean(AGENTS_MD)


def test_a_changed_snapshot_page_is_refused(snapshots):
    snapshot._content_file("two-pages", TOOLS_URL).write_text("# Tools\n\nedited\n", encoding="utf-8")

    with pytest.raises(snapshot.SnapshotError, match="no longer matches"):
        snapshot.load_snapshot("two-pages")


def test_a_missing_snapshot_page_is_refused(snapshots):
    snapshot._content_file("two-pages", TOOLS_URL).unlink()

    with pytest.raises(snapshot.SnapshotError, match="content missing"):
        snapshot.load_snapshot("two-pages")


def test_snapshot_id_ignores_page_order():
    a = snapshot.SnapshotPage(url="https://x/a.md", source="langchain", sha256="1")
    b = snapshot.SnapshotPage(url="https://x/b.md", source="langchain", sha256="2")

    assert snapshot.snapshot_id((a, b)) == snapshot.snapshot_id((b, a))
    assert snapshot.snapshot_id((a, b)) != snapshot.snapshot_id((a, replace(b, sha256="3")))


# --- the extracted namespace -------------------------------------------------
EXTRACT_MODEL = "extract-model"


def _write_cache(path, settings, skip=0):
    """A cache with ok records for every chunk of the snapshot but the last `skip`."""
    items = corpus_chunks(snapshot.load_snapshot(settings.snapshot), RecursiveChunker(settings))
    lines = []
    for _, chunk in items[: len(items) - skip]:
        names = ["create_agent", "ToolMessage"] if "Tools" in chunk.title else ["create_agent", "tools"]
        lines.append(
            vars(
                Record(
                    chunk.id,
                    text_hash(chunk.text),
                    EXTRACT_MODEL,
                    PROMPT_VERSION,
                    tuple({"name": n, "type": "class", "description": n} for n in names),
                    ({"source": names[0], "target": names[1], "predicate": "uses"},),
                )
            )
        )
    path.write_text("".join(json.dumps(line) + "\n" for line in lines), encoding="utf-8")
    return items


def _extracted_settings(cache, name="two-pages"):
    return replace(_settings(name), extract_model=EXTRACT_MODEL, extract_cache=str(cache))


def _build_extracted(store, settings, build_id="e1", partial=False):
    return asyncio.run(
        build_extracted(
            settings, store, RecursiveChunker(settings), CountingEmbedder(), build_id, partial=partial
        )
    )


def test_extracted_build_holds_the_structural_chunk_ids_with_provenance(snapshots, tmp_path):
    settings = _extracted_settings(tmp_path / "cache.jsonl")
    items = _write_cache(tmp_path / "cache.jsonl", settings)
    store = InMemoryGraphStore()
    _build(store)

    counts = _build_extracted(store, settings)

    passages = {key for (label, key) in store.nodes if label == PASSAGE.label}
    chunks = {key for (label, key) in store.nodes if label == CHUNK.label}
    assert passages == chunks == {c.id for _, c in items}
    assert counts["extracted"] == counts["chunks"] == len(items)
    assert store.vector_dimensions == {"Chunk": 2, "Passage": 2}
    agent = store.nodes[(ENTITY.label, "create agent")]
    assert agent["mentions"] == len(items) and agent["model"] == EXTRACT_MODEL
    llm_edges = [p for k, p in store.edges.items() if k[0] in ("HAS_ENTITY", "RELATED")]
    assert llm_edges and all(all(p.get(n) for n in PROVENANCE) for p in llm_edges)
    record = store.nodes[(BUILD.label, EXTRACTED)]
    assert (record["chunks_total"], record["chunks_extracted"]) == (len(items), len(items))
    assert record["extract_model"] == EXTRACT_MODEL and record["prompt_version"] == PROMPT_VERSION


def test_extracted_build_refuses_an_incomplete_cache_unless_partial(snapshots, tmp_path):
    settings = _extracted_settings(tmp_path / "cache.jsonl")
    items = _write_cache(tmp_path / "cache.jsonl", settings, skip=1)
    store = InMemoryGraphStore()

    with pytest.raises(IncompleteExtraction, match=f"{len(items) - 1} of {len(items)}"):
        _build_extracted(store, settings)
    assert store.nodes == {}

    counts = _build_extracted(store, settings, partial=True)
    assert counts["extracted"] == len(items) - 1
    assert store.nodes[(BUILD.label, EXTRACTED)]["chunks_extracted"] == len(items) - 1


def test_records_from_another_model_do_not_count(snapshots, tmp_path):
    settings = _extracted_settings(tmp_path / "cache.jsonl")
    _write_cache(tmp_path / "cache.jsonl", settings)
    with pytest.raises(IncompleteExtraction, match="0 of"):
        _build_extracted(InMemoryGraphStore(), replace(settings, extract_model="other"))


def test_an_extracted_rebuild_converges_and_leaves_the_structural_graph_alone(snapshots, tmp_path):
    settings = _extracted_settings(tmp_path / "cache.jsonl")
    _write_cache(tmp_path / "cache.jsonl", settings)
    store = InMemoryGraphStore()
    _build(store, build_id="s1")
    _build_extracted(store, settings, build_id="e1")
    first = store.content()

    counts = _build_extracted(store, settings, build_id="e2")

    assert counts["pruned"] == 0 and counts["embedded"] == 0
    assert store.content() == first
    structural = [p for k, p in store.nodes.items() if store.namespaces[k] == STRUCTURAL]
    assert {p["build_id"] for p in structural} == {"s1"}


def test_a_smaller_snapshot_prunes_only_the_extracted_namespace(snapshots, tmp_path):
    settings = _extracted_settings(tmp_path / "cache.jsonl")
    _write_cache(tmp_path / "cache.jsonl", settings)
    store = InMemoryGraphStore()
    _build(store, build_id="s1")
    _build_extracted(store, settings, build_id="e1")

    small = _extracted_settings(tmp_path / "cache.jsonl", "agents-only")
    counts = _build_extracted(store, small, build_id="e2")

    assert counts["pruned"] > 0
    assert (ENTITY.label, "toolmessage") not in store.nodes
    assert (PAGE.label, TOOLS_URL) in store.nodes, "the structural graph is another namespace"
