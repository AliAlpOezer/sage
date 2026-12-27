"""Core data shapes shared by every component."""

import hashlib
import uuid
from dataclasses import dataclass


@dataclass(frozen=True)
class Page:
    url: str
    title: str
    markdown: str


@dataclass(frozen=True)
class Chunk:
    id: str
    text: str
    source_url: str
    title: str
    position: int
    # Heading path on the page ("Agents > Tools"); "" when unknown. Not part of the id.
    section: str = ""

    @property
    def situated(self) -> str:
        """The text under its page title and heading path, so it can be judged on its own."""
        return " > ".join(filter(None, (self.title, self.section))) + "\n" + self.text

    @staticmethod
    def make_id(source_url: str, text: str) -> str:
        """Content-hash id: same content -> same id -> idempotent upserts."""
        digest = hashlib.sha256(f"{source_url}\n{text}".encode()).hexdigest()
        # Qdrant only accepts UUIDs or unsigned ints as point ids, so the
        # hash is formatted as a (deterministic) UUID.
        return str(uuid.UUID(hex=digest[:32]))


@dataclass(frozen=True)
class ScoredChunk:
    chunk: Chunk
    score: float
