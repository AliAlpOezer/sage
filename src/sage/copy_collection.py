"""Copy a collection into the configured store, from that store or an embedded folder.

Moves vectors to Qdrant Cloud without embedding anything again, and adds what an older
collection lacks: keyword vectors and each chunk's section. Repeatable: points keep ids.

    uv run python -m sage.copy_collection tech-docs --to tech-docs-hybrid
    uv run python -m sage.copy_collection langchain-2026-11-16 --from-path data/qdrant
"""

import argparse
from collections.abc import Iterator
from dataclasses import replace
from itertools import batched

from qdrant_client import QdrantClient

from sage.adapters.qdrant_store import QdrantStore, chunk_of, connect
from sage.config import Settings
from sage.models import Chunk
from sage.sections import with_sections_by_page

BATCH = 256


def _scroll(client: QdrantClient, collection: str) -> Iterator[tuple[Chunk, list[float]]]:
    offset = None
    while True:
        points, offset = client.scroll(
            collection, limit=BATCH, offset=offset, with_payload=True, with_vectors=True
        )
        for point in points:
            vector = point.vector[""] if isinstance(point.vector, dict) else point.vector
            yield chunk_of(point.id, point.payload), vector
        if offset is None:
            return


def copy(source: QdrantClient, collection: str, target: QdrantStore) -> int:
    rows = list(_scroll(source, collection))
    vector_of = {chunk.id: vector for chunk, vector in rows}
    chunks = with_sections_by_page(chunk for chunk, _ in rows)
    target.ensure_collection(dimension=len(rows[0][1]))
    done = 0
    for batch in batched(chunks, BATCH):
        target.upsert(batch, [vector_of[chunk.id] for chunk in batch])
        done += len(batch)
        print(f"  copied {done}/{len(chunks)}")
    return done


def main() -> None:
    settings = Settings.from_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("collection")
    parser.add_argument("--to", help="target collection (default: the same name)")
    parser.add_argument("--from-path", help="embedded store to read (default: the configured store)")
    args = parser.parse_args()
    name = args.to or args.collection
    same_store = not args.from_path or (
        not settings.qdrant_url and args.from_path == settings.qdrant_path
    )
    if same_store and name == args.collection:
        raise SystemExit("source and target are the same collection: name another with --to")

    target = QdrantStore(replace(settings, collection=name))
    # An embedded store allows one client per folder, so the same store shares the target's.
    source = target.client if same_store else connect(
        replace(settings, qdrant_url="", qdrant_path=args.from_path)
    )
    copied = copy(source, args.collection, target)
    held = target.count()
    print(f"{name} now holds {held} points")
    if held < copied:
        raise SystemExit(f"copied {copied} points but the target holds {held}")


if __name__ == "__main__":
    main()
