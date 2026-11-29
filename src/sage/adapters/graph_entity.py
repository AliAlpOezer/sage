"""RetrievalStrategy adapter: `graph-entity`, one hop out from vector seeds over LLM-extracted entities.

The same recipe as `graph-local` (G20) on the other graph (G27, G28): only the edges
differ, so a score gap between the two is down to what the LLM extracted versus what
the pages' own markup says.

1. Seed: the `graph_seed_k` passages nearest the question in the Extracted namespace's
   own vector index. Neither Qdrant nor the structural graph is touched (invariant 1).
2. Expand one hop from each seed through its entities: passages that mention the same
   entity, and passages that mention an entity the LLM related to one of the seed's
   (a link the docs may never make). An entity mentioned in m passages weighs
   1/sqrt(m); a related entity counts `WEIGHT_RELATED` times that. Entities mentioned in
   more than `MAX_MENTIONS` passages are not walked through: they connect everything.
3. Support and rank: as `graph-local` (`sage.adapters.graph_rank`).
"""

import asyncio

from sage.adapters.graph_rank import rank
from sage.config import Settings
from sage.factory import make_embedder, make_graph_store, register_strategy
from sage.graph.current import StaleGraph, check_build
from sage.graph.extract import PROMPT_VERSION
from sage.graph.schema import (
    EMBEDDING,
    ENTITY,
    EXTRACTED,
    HAS_ENTITY,
    PASSAGE,
    PASSAGE_VECTOR_INDEX,
    RELATED,
)
from sage.models import Chunk, ScoredChunk

# A passage that shares an entity with the seed outranks one reached through a relation:
# the relation is the LLM's claim, the shared mention is in both texts.
WEIGHT_RELATED = 0.5
# Hub cut-off: about 1 in 25 passages. Its weight would be under 0.07 anyway.
MAX_MENTIONS = 200


def _labels(node_type) -> str:
    return f"`{node_type.label}`:`{node_type.namespace}`"


_P, _E = _labels(PASSAGE), _labels(ENTITY)

SEED_QUERY = (
    f"CYPHER 25 MATCH (p:`{PASSAGE.label}`) "
    f"SEARCH p IN (VECTOR INDEX `{PASSAGE_VECTOR_INDEX}` FOR $vector LIMIT $n) SCORE AS similarity "
    f"RETURN p.`{PASSAGE.key}` AS id, similarity"
)

EXPAND_QUERY = (
    "CYPHER 25 UNWIND $seeds AS seed "
    f"MATCH (s:{_P} {{`{PASSAGE.key}`: seed}}) "
    "CALL (s) { "
    f"  MATCH (s)-[:`{HAS_ENTITY.type}`]->(e:{_E})<-[:`{HAS_ENTITY.type}`]-(c:{_P}) "
    "   WHERE e.mentions <= $max_mentions AND c <> s "
    "   RETURN c, 1.0 / sqrt(e.mentions) AS weight "
    "  UNION ALL "
    f"  MATCH (s)-[:`{HAS_ENTITY.type}`]->(near:{_E})-[:`{RELATED.type}`]-(e:{_E}) "
    "   WHERE near.mentions <= $max_mentions AND e.mentions <= $max_mentions "
    f"  MATCH (e)<-[:`{HAS_ENTITY.type}`]-(c:{_P}) WHERE c <> s "
    "   RETURN c, $w_related / sqrt(e.mentions) AS weight "
    "} "
    "WITH seed, c, max(weight) AS weight "
    f"RETURN seed, c.`{PASSAGE.key}` AS candidate, weight, "
    f"vector.similarity.cosine(c.`{EMBEDDING}`, $vector) AS similarity"
)

FETCH_QUERY = (
    "CYPHER 25 UNWIND $ids AS id "
    f"MATCH (p:{_P} {{`{PASSAGE.key}`: id}}) "
    f"RETURN p.`{PASSAGE.key}` AS id, p.text AS text, p.source_url AS source_url, p.title AS title, "
    "p.position AS position"
)


@register_strategy("graph-entity")
class GraphEntityStrategy:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.embedder = make_embedder(settings)
        self.store = make_graph_store(settings)

    def _check(self) -> None:
        build = check_build(
            self.store, self.settings, embeds_questions=True, namespace=EXTRACTED
        )
        wanted = (self.settings.resolved_extract_model, PROMPT_VERSION)
        if (build["extract_model"], build["prompt_version"]) != wanted:
            raise StaleGraph(
                f"the extracted graph comes from {build['extract_model']!r} / {build['prompt_version']!r}, "
                f"not {wanted[0]!r} / {wanted[1]!r}: set SAGE_EXTRACT_MODEL or rebuild it"
            )
        if (
            build["chunks_extracted"] < build["chunks_total"]
            and not self.settings.graph_entity_partial
        ):
            raise StaleGraph(
                f"the extracted graph covers {build['chunks_extracted']} of {build['chunks_total']} chunks: "
                "finish `python -m sage.graph.extract` and rebuild, or set SAGE_GRAPH_ENTITY_PARTIAL=1 "
                "for a development run (never for a score)"
            )

    def retrieve(self, question: str, k: int) -> list[ScoredChunk]:
        self._check()
        vector = asyncio.run(self.embedder.embed([question]))[0]
        seed_rows = self.store.read(
            SEED_QUERY, {"vector": vector, "n": max(k, self.settings.graph_seed_k)}
        )
        seeds = {row["id"]: row["similarity"] for row in seed_rows}
        edges = self.store.read(
            EXPAND_QUERY,
            {
                "seeds": list(seeds),
                "vector": vector,
                "w_related": WEIGHT_RELATED,
                "max_mentions": MAX_MENTIONS,
            },
        )
        fused = rank(seeds, edges, k)
        rows = {
            row["id"]: row
            for row in self.store.read(FETCH_QUERY, {"ids": [c for c, _ in fused]})
        }
        return [
            ScoredChunk(
                chunk=Chunk(
                    id=chunk_id,
                    text=rows[chunk_id]["text"],
                    source_url=rows[chunk_id]["source_url"],
                    title=rows[chunk_id]["title"],
                    position=rows[chunk_id]["position"],
                ),
                score=score,
            )
            for chunk_id, score in fused
        ]
