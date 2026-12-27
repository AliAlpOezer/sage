"""BM25 as sparse vectors, so the vector database does the keyword search.

BM25 is a dot product: a document weight per term (its frequency, damped and normalized by
length) times the term's rarity. The document weights are computed here and stored with
the chunk; Qdrant multiplies in the rarity (its IDF modifier) from its own counts. No
index is held or rebuilt in this process.
"""

import re
import zlib
from collections import Counter

from qdrant_client.models import SparseVector

from sage.models import Chunk

_WORD = re.compile(r"[a-z0-9]+")
_TOKEN = re.compile(r"[a-z_][a-z0-9_.]*[a-z0-9]|[a-z0-9]+")

# BM25's usual constants. The average length is fixed, not measured per corpus: a chunk's
# weights must not change when other chunks are added.
_K1 = 1.5
_B = 0.75
_AVERAGE_TOKENS = 160


def tokenize(text: str) -> list[str]:
    """Lower-case words; an identifier counts whole and in parts.

    `create_agent` gives create, agent and create_agent: the parts match prose, the whole
    is rare and singles out the chunks that name it.
    """
    tokens: list[str] = []
    for token in _TOKEN.findall(text.lower()):
        words = _WORD.findall(token)
        tokens += words
        if len(words) > 1:
            tokens.append(token)
    return tokens


def _term_id(token: str) -> int:
    return zlib.crc32(token.encode())


def _searchable(chunk: Chunk) -> str:
    """The chunk plus its page's title and URL words, which its own text rarely repeats."""
    path = chunk.source_url.split("/", 3)[-1]
    return f"{chunk.title} {re.sub(r'[/.-]', ' ', path)} {chunk.text}"


def document_vector(chunk: Chunk) -> SparseVector:
    counts = Counter(_term_id(token) for token in tokenize(_searchable(chunk)))
    length = counts.total()
    damping = _K1 * (1 - _B + _B * length / _AVERAGE_TOKENS)
    return SparseVector(
        indices=list(counts),
        values=[count * (_K1 + 1) / (count + damping) for count in counts.values()],
    )


def query_vector(question: str) -> SparseVector:
    counts = Counter(_term_id(token) for token in tokenize(question))
    return SparseVector(indices=list(counts), values=[float(count) for count in counts.values()])
