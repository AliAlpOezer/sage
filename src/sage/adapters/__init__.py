"""Backend implementations.

Importing this package registers every adapter with the factory. Add new
adapter modules to the imports below.
"""

from sage.adapters import (  # noqa: F401
    agent,
    bm25_store,
    chat_generator,
    chunkers,
    contextual,
    focused,
    graph_entity,
    graph_local,
    neo4j_store,
    openrouter_embedder,
    qdrant_store,
    rerank,
    text2cypher,
    vector_strategy,
)
