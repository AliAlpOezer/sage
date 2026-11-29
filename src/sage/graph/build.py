"""Build a graph namespace from a frozen snapshot: parse -> embed -> merge -> prune.

    SAGE_SNAPSHOT=langchain-2026-11-16 uv run python -m sage.graph.build [structural]
    SAGE_SNAPSHOT=langchain-2026-11-16 uv run python -m sage.graph.build extracted [--partial]

`structural` parses the pages' own markup (graph.md G7). `extracted` loads the entity
cache that `sage.graph.extract` wrote (G13); it refuses an incomplete cache unless
`--partial` is given, and records the coverage on its Build node either way.

Repeatable: every node and edge is merged by key and stamped with this run's build
id; what an earlier build left behind is pruned only after this one fully succeeded,
so a failed run never leaves the graph smaller than before. Nodes that already carry
an embedding from the same model are not embedded again.
"""

import argparse
import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from itertools import batched
from pathlib import Path

from sage.config import Settings
from sage.factory import make_chunker, make_embedder, make_graph_store
from sage.graph.entities import build_extraction
from sage.graph.extract import PROMPT_VERSION, corpus_chunks, read_cache
from sage.graph.schema import (
    BUILD,
    CHUNK,
    EMBEDDING,
    EMBEDDING_MODEL,
    EXTRACTED,
    EXTRACTED_BUILD,
    PASSAGE,
    STRUCTURAL,
    Node,
    NodeType,
)
from sage.graph.structural import build_structure
from sage.ports import Chunker, Embedder, GraphStore
from sage.snapshot import Manifest, load_snapshot, read_manifest

# Nodes embedded and written per round; bounds memory (a vector is ~50 KB as floats).
EMBED_BATCH = 256


class IncompleteExtraction(RuntimeError):
    """The entity cache does not cover every chunk of the snapshot."""


def _require_snapshot(settings: Settings) -> Manifest:
    if not settings.snapshot:
        raise ValueError(
            "the graph is built only from a frozen snapshot (graph.md invariant 4): set SAGE_SNAPSHOT"
        )
    return read_manifest(settings.snapshot)


async def _merge_embedded(
    store: GraphStore,
    node_type: NodeType,
    nodes: Sequence[Node],
    embedder: Embedder,
    model: str,
    build_id: str,
) -> int:
    """Merge `nodes`, embedding the `text` of those without a vector from `model`; returns how many."""
    embedded = store.keys(node_type, {EMBEDDING_MODEL: model})
    fresh = [n for n in nodes if n.key not in embedded]
    store.merge_nodes([n for n in nodes if n.key in embedded], build_id)
    for round_, batch in enumerate(batched(fresh, EMBED_BATCH)):
        vectors = await embedder.embed([n.props["text"] for n in batch])
        if round_ == 0:
            store.ensure_vector_index(node_type, len(vectors[0]))
        store.merge_nodes(
            [
                Node(
                    node_type,
                    n.key,
                    {**n.props, EMBEDDING: list(vector), EMBEDDING_MODEL: model},
                )
                for n, vector in zip(batch, vectors, strict=True)
            ],
            build_id,
        )
    return len(fresh)


def _stamp(manifest: Manifest, settings: Settings) -> dict:
    return {
        "snapshot": manifest.name,
        "snapshot_id": manifest.id,
        EMBEDDING_MODEL: settings.embedding_model,
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
    }


async def build(
    settings: Settings,
    store: GraphStore,
    chunker: Chunker,
    embedder: Embedder,
    build_id: str,
) -> dict[str, int]:
    """Bring `store`'s structural graph in line with `settings.snapshot`; returns counts."""
    manifest = _require_snapshot(settings)
    structure = build_structure(load_snapshot(settings.snapshot), chunker)
    chunks = [n for n in structure.nodes if n.type is CHUNK]

    store.ensure_constraints()
    store.merge_nodes([n for n in structure.nodes if n.type is not CHUNK], build_id)
    fresh = await _merge_embedded(
        store, CHUNK, chunks, embedder, settings.embedding_model, build_id
    )
    store.merge_edges(structure.edges, build_id)
    store.merge_nodes([Node(BUILD, STRUCTURAL, _stamp(manifest, settings))], build_id)
    pruned = store.prune(STRUCTURAL, build_id)
    return {
        "nodes": len(structure.nodes),
        "edges": len(structure.edges),
        "chunks": len(chunks),
        "embedded": fresh,
        "pruned": pruned,
    }


async def build_extracted(
    settings: Settings,
    store: GraphStore,
    chunker: Chunker,
    embedder: Embedder,
    build_id: str,
    *,
    partial: bool = False,
) -> dict[str, int]:
    """Bring `store`'s extracted graph in line with the entity cache; returns counts."""
    manifest = _require_snapshot(settings)
    items = corpus_chunks(load_snapshot(settings.snapshot), chunker)
    model = settings.resolved_extract_model
    extraction = build_extraction(
        items, read_cache(Path(settings.extract_cache)), model
    )
    if extraction.extracted < extraction.total and not partial:
        raise IncompleteExtraction(
            f"{extraction.extracted} of {extraction.total} chunks are extracted with {model} / "
            f"{PROMPT_VERSION}: run `python -m sage.graph.extract` until it reports complete, "
            "or pass --partial for a development build that scoring will refuse"
        )
    structure = extraction.structure
    passages = [n for n in structure.nodes if n.type is PASSAGE]

    store.ensure_constraints()
    store.merge_nodes([n for n in structure.nodes if n.type is not PASSAGE], build_id)
    fresh = await _merge_embedded(
        store, PASSAGE, passages, embedder, settings.embedding_model, build_id
    )
    store.merge_edges(structure.edges, build_id)
    stamp = {
        **_stamp(manifest, settings),
        "extract_model": model,
        "prompt_version": PROMPT_VERSION,
        "chunks_total": extraction.total,
        "chunks_extracted": extraction.extracted,
    }
    store.merge_nodes([Node(EXTRACTED_BUILD, EXTRACTED, stamp)], build_id)
    pruned = store.prune(EXTRACTED, build_id)
    return {
        "nodes": len(structure.nodes),
        "edges": len(structure.edges),
        "chunks": len(passages),
        "extracted": extraction.extracted,
        "embedded": fresh,
        "pruned": pruned,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "namespace",
        nargs="?",
        choices=("structural", "extracted"),
        default="structural",
    )
    parser.add_argument(
        "--partial", action="store_true", help="extracted: load an incomplete cache"
    )
    args = parser.parse_args()

    settings = Settings.from_env()
    build_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    parts = (
        settings,
        make_graph_store(settings),
        make_chunker(settings),
        make_embedder(settings),
        build_id,
    )
    if args.namespace == "structural":
        counts = asyncio.run(build(*parts))
        coverage = ""
    else:
        counts = asyncio.run(build_extracted(*parts, partial=args.partial))
        coverage = f"; {counts['extracted']} of {counts['chunks']} chunks extracted"
    print(
        f"{args.namespace} build {build_id} from snapshot {settings.snapshot}: {counts['nodes']} nodes, "
        f"{counts['edges']} edges; embedded {counts['embedded']} of {counts['chunks']} chunks{coverage}, "
        f"pruned {counts['pruned']} stale items"
    )


if __name__ == "__main__":
    main()
