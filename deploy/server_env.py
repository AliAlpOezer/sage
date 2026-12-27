"""Print the settings the served API needs, from .env, in systemd's EnvironmentFile format."""

import re

from dotenv import dotenv_values

# Ingestion, evals, the judge and the graph stay on the machine they run on, keys included.
_SERVED = re.compile(
    r"OPENROUTER_API_KEY_\d+|QDRANT_API_KEY|SAGE_(QDRANT_URL|COLLECTION|SOURCES|EMBEDDER|EMBEDDING_MODEL|"
    r"VECTOR_STORE|GENERATOR|GENERATION_\w+|STRATEGY|SPARSE_RETRIEVER|RERANKER|FOCUS_\w+|TOP_K)"
)

for name, value in dotenv_values(".env").items():
    if value and _SERVED.fullmatch(name):
        escaped = value.replace("\\", "\\\\").replace('"', '\\"')
        print(f'{name}="{escaped}"')
