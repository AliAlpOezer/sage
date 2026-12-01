import pytest

from sage import factory
from sage.adapters import graph_entity
from sage.adapters.graph_entity import GraphEntityStrategy
from sage.config import Settings
from sage.graph.current import EXTRACTED_BUILD_QUERY, StaleGraph
from sage.graph.extract import PROMPT_VERSION
from sage.ports import EmptyIndex, RetrievalStrategy

BUILD_ROW = {
    "snapshot": "snap",
    "snapshot_id": "abc",
    "embedding_model": "model-a",
    "extract_model": "extractor",
    "prompt_version": PROMPT_VERSION,
    "chunks_total": 10,
    "chunks_extracted": 10,
}


class FakeExtractedGraph:
    """Answers graph-entity's queries from canned rows; anything else fails the test."""

    def __init__(self, seeds=None, edges=(), build=None):
        self.seeds = seeds or {}
        self.edges = list(edges)  # (seed, candidate, weight, similarity)
        self.build = BUILD_ROW if build is None else build
        self.reads: list[str] = []
        self.params: list[dict] = []

    def read(self, cypher, params=None):
        self.reads.append(cypher)
        self.params.append(params or {})
        if cypher == EXTRACTED_BUILD_QUERY:
            return [self.build] if self.build else []
        if cypher == graph_entity.SEED_QUERY:
            ranked = sorted(self.seeds.items(), key=lambda kv: -kv[1])[: params["n"]]
            return [{"id": i, "similarity": s} for i, s in ranked]
        if cypher == graph_entity.EXPAND_QUERY:
            return [
                {"seed": s, "candidate": c, "weight": w, "similarity": sim}
                for s, c, w, sim in self.edges
                if s in params["seeds"]
            ]
        if cypher == graph_entity.FETCH_QUERY:
            return [
                {
                    "id": i,
                    "text": f"text {i}",
                    "source_url": f"https://x/{i}.md",
                    "title": i,
                    "position": 0,
                }
                for i in params["ids"]
            ]
        raise AssertionError(f"unexpected query: {cypher}")


_GRAPH = FakeExtractedGraph()


@factory.register_graph_store("fake-extracted-test")
def _fake_graph(settings: Settings) -> FakeExtractedGraph:
    return _GRAPH


@factory.register_embedder("unit-test-entity")
class UnitEmbedder:
    def __init__(self, settings: Settings):
        pass

    async def embed(self, texts):
        return [[1.0, 0.0] for _ in texts]


@factory.register_vector_store("raising-test-entity")
def _raising_store(settings: Settings):
    raise AssertionError(
        "a graph strategy must never build the vector store (graph.md invariant 1)"
    )


def _settings(**overrides) -> Settings:
    base = {
        "strategy": "graph-entity",
        "graph_store": "fake-extracted-test",
        "neo4j_uri": "fake://graph-entity-test",
        "embedder": "unit-test-entity",
        "embedding_model": "model-a",
        "vector_store": "raising-test-entity",
        "snapshot": "snap",
        "extract_model": "extractor",
        "graph_seed_k": 3,
    }
    return Settings(**{**base, **overrides})


@pytest.fixture
def graph():
    # "bridge" shares an entity with seed a and is related-entity reachable from b; it sits
    # below every seed in similarity. "c" is a seed nothing points at.
    _GRAPH.__init__(
        seeds={"a": 0.90, "b": 0.85, "c": 0.84, "d": 0.10},
        edges=[
            ("a", "bridge", 0.7, 0.70),
            ("b", "bridge", 0.35, 0.70),
            ("c", "lonely", 0.05, 0.20),
        ],
    )
    return _GRAPH


def test_strategy_satisfies_the_port(graph):
    assert isinstance(GraphEntityStrategy(_settings()), RetrievalStrategy)


def test_a_passage_two_seeds_reach_through_entities_outranks_an_unsupported_seed(graph):
    hits = GraphEntityStrategy(_settings()).retrieve("q", 3)
    ids = [h.chunk.id for h in hits]
    assert "bridge" in ids and "c" not in ids


def test_answers_from_the_extracted_namespace_only(graph):
    factory.make_strategy(_settings()).retrieve("q", 2)
    for cypher in graph.reads[1:]:
        assert "`Passage`" in cypher and "`Chunk`" not in cypher
    for cypher in (graph_entity.EXPAND_QUERY, graph_entity.FETCH_QUERY):
        assert ":`Passage`:`Extracted`" in cypher
    writes = ("CREATE", "MERGE", "DELETE", " SET ", "REMOVE")
    assert not any(w in q.upper() for q in graph.reads for w in writes)


def test_hub_entities_are_capped_by_a_parameter(graph):
    GraphEntityStrategy(_settings()).retrieve("q", 2)
    expand = graph.params[graph.reads.index(graph_entity.EXPAND_QUERY)]
    assert expand["max_mentions"] == graph_entity.MAX_MENTIONS


def test_unbuilt_graph_raises_empty_index(graph):
    graph.build = {}
    with pytest.raises(EmptyIndex, match="sage.graph.extract"):
        GraphEntityStrategy(_settings()).retrieve("q", 2)


@pytest.mark.parametrize(
    ("field", "value", "match"),
    [
        ("snapshot", "other", "snapshot"),
        ("embedding_model", "model-b", "embedded"),
        ("extract_model", "another-llm", "SAGE_EXTRACT_MODEL"),
        ("prompt_version", "entities-v0", "SAGE_EXTRACT_MODEL"),
    ],
)
def test_a_graph_from_another_corpus_or_extraction_is_refused(
    graph, field, value, match
):
    graph.build = {**BUILD_ROW, field: value}
    with pytest.raises(StaleGraph, match=match):
        GraphEntityStrategy(_settings()).retrieve("q", 2)


def test_a_partial_extraction_is_refused_unless_allowed(graph):
    graph.build = {**BUILD_ROW, "chunks_extracted": 4}
    with pytest.raises(StaleGraph, match="4 of 10"):
        GraphEntityStrategy(_settings()).retrieve("q", 2)
    assert GraphEntityStrategy(_settings(graph_entity_partial=True)).retrieve("q", 2)
