"""The extracted graph: extraction records -> nodes and edges, pure and deterministic.

    (:Passage)-[:HAS_ENTITY]->(:Entity)-[:RELATED {predicates}]->(:Entity)

A Passage is a copy of one chunk, so the namespace seeds and answers without touching
the structural graph (G11). Entities from different chunks merge on `entity_key`
(G26). Every Entity and every edge carries the chunk ids it came from, the model and
the prompt version (invariant 5); a record without them is refused.
"""

from collections import Counter, defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from sage.graph.extract import PROMPT_VERSION, Record, entity_key, text_hash
from sage.graph.schema import (
    ENTITY,
    HAS_ENTITY,
    PASSAGE,
    PROVENANCE,
    RELATED,
    Edge,
    Node,
)
from sage.graph.structural import Structure
from sage.models import Chunk, Page


class MissingProvenance(ValueError):
    """An extraction record or derived item lacks its chunk id, model or prompt version."""


@dataclass(frozen=True)
class Extraction:
    structure: Structure
    total: int  # chunks in the corpus
    extracted: int  # chunks with a successful record for this model and prompt version


def _check(record: Record) -> None:
    if not (record.chunk_id and record.model and record.prompt_version):
        raise MissingProvenance(
            f"extraction record without provenance: {record!r}"[:300]
        )


def _most_common(values: Sequence[str]) -> str:
    """The most frequent value; ties go to the one seen first."""
    counts = Counter(values)
    return max(counts, key=lambda v: (counts[v], -values.index(v)))


def build_extraction(
    items: Sequence[tuple[Page, Chunk]],
    cache: Mapping[tuple[str, str, str, str], Record],
    model: str,
    prompt_version: str = PROMPT_VERSION,
) -> Extraction:
    """Passages for every chunk; entities and relations from the chunks extracted so far."""
    passages: dict[str, Node] = {}
    spellings: dict[str, list[str]] = defaultdict(list)
    types: dict[str, list[str]] = defaultdict(list)
    descriptions: dict[str, str] = {}
    entity_chunks: dict[str, list[str]] = defaultdict(list)
    relations: dict[tuple[str, str], dict[str, set[str]]] = defaultdict(
        lambda: {"predicates": set(), "chunk_ids": set()}
    )
    extracted = 0

    for _, chunk in items:
        if chunk.id in passages:
            continue
        passages[chunk.id] = Node(
            PASSAGE,
            chunk.id,
            {
                "text": chunk.text,
                "source_url": chunk.source_url,
                "title": chunk.title,
                "position": chunk.position,
            },
        )
        record = cache.get((chunk.id, text_hash(chunk.text), model, prompt_version))
        if record is None or not record.ok:
            continue
        _check(record)
        extracted += 1
        for entity in record.entities:
            key = entity_key(entity["name"])
            spellings[key].append(entity["name"])
            types[key].append(entity["type"])
            if entity.get("description") and key not in descriptions:
                descriptions[key] = entity["description"]
            if not entity_chunks[key] or entity_chunks[key][-1] != chunk.id:
                entity_chunks[key].append(chunk.id)
        for relation in record.relations:
            ends = (entity_key(relation["source"]), entity_key(relation["target"]))
            relations[ends]["predicates"].add(relation["predicate"])
            relations[ends]["chunk_ids"].add(chunk.id)

    provenance = {"model": model, "prompt_version": prompt_version}
    entities = [
        Node(
            ENTITY,
            key,
            {
                "name": _most_common(spellings[key]),
                "type": _most_common(types[key]),
                "description": descriptions.get(key, ""),
                "mentions": len(chunk_ids),
                "chunk_ids": chunk_ids,
                **provenance,
            },
        )
        for key, chunk_ids in entity_chunks.items()
    ]
    edges = [
        Edge(HAS_ENTITY, chunk_id, key, {"chunk_ids": [chunk_id], **provenance})
        for key, chunk_ids in entity_chunks.items()
        for chunk_id in chunk_ids
    ]
    edges += [
        Edge(
            RELATED,
            source,
            target,
            {
                "predicates": sorted(found["predicates"]),
                "chunk_ids": sorted(found["chunk_ids"]),
                **provenance,
            },
        )
        for (source, target), found in sorted(relations.items())
        if source in entity_chunks and target in entity_chunks
    ]
    for item in (*entities, *edges):
        if any(not item.props.get(name) for name in PROVENANCE):
            raise MissingProvenance(f"{item!r} lacks provenance"[:300])

    return Extraction(
        structure=Structure(nodes=(*passages.values(), *entities), edges=tuple(edges)),
        total=len(passages),
        extracted=extracted,
    )
