"""Which build a graph namespace holds, and whether a strategy may answer from it.

Every graph strategy calls `check_build` before its first query, so a graph built from
another snapshot or embedding model is refused instead of being scored as if it were
this corpus (graph.md G9, invariant 3).
"""

from typing import Any

from sage.config import Settings
from sage.graph.schema import (
    BUILD,
    EMBEDDING_MODEL,
    EXTRACTED,
    EXTRACTED_BUILD,
    STRUCTURAL,
    NodeType,
)
from sage.ports import EmptyIndex, GraphStore


def _build_query(build: NodeType) -> str:
    return (
        f"MATCH (b:`{build.label}`:`{build.namespace}` {{`{build.key}`: $namespace}}) "
        f"RETURN b.snapshot AS snapshot, b.snapshot_id AS snapshot_id, "
        f"b.`{EMBEDDING_MODEL}` AS embedding_model, b.extract_model AS extract_model, "
        "b.prompt_version AS prompt_version, b.chunks_total AS chunks_total, "
        "b.chunks_extracted AS chunks_extracted"
    )


BUILD_QUERY = _build_query(BUILD)
EXTRACTED_BUILD_QUERY = _build_query(EXTRACTED_BUILD)
_QUERIES = {STRUCTURAL: BUILD_QUERY, EXTRACTED: EXTRACTED_BUILD_QUERY}
_BUILD_COMMANDS = {
    STRUCTURAL: "SAGE_SNAPSHOT=<name> uv run python -m sage.graph.build",
    EXTRACTED: "SAGE_SNAPSHOT=<name> uv run python -m sage.graph.extract, then sage.graph.build extracted",
}


class StaleGraph(RuntimeError):
    """The graph was built from another snapshot or embedding model than the settings name."""


def check_build(
    store: GraphStore,
    settings: Settings,
    *,
    embeds_questions: bool,
    namespace: str = STRUCTURAL,
) -> dict[str, Any]:
    """Raise unless `namespace` holds a build of `settings.snapshot`; returns its Build row.

    `embeds_questions`: the strategy compares question embeddings with the graph's,
    so the build's embedding model must also be the configured one.
    """
    rows = store.read(_QUERIES[namespace], {"namespace": namespace})
    if not rows:
        raise EmptyIndex(
            f"the {namespace.lower()} graph is not built - run: {_BUILD_COMMANDS[namespace]}"
        )
    build = rows[0]
    if settings.snapshot and build["snapshot"] != settings.snapshot:
        raise StaleGraph(
            f"the {namespace.lower()} graph was built from snapshot {build['snapshot']!r}, not "
            f"{settings.snapshot!r}: rebuild it with sage.graph.build"
        )
    if embeds_questions and build["embedding_model"] != settings.embedding_model:
        raise StaleGraph(
            f"the graph's chunks were embedded with {build['embedding_model']!r}, but questions would "
            f"be embedded with {settings.embedding_model!r}: rebuild the graph or change the model"
        )
    return build
