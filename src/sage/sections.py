"""Which section of its page a chunk came from.

A chunk rarely repeats the heading it sits under, so on its own it does not say what it
is about. The path is read from the page's chunks rather than its markdown, so chunks
already stored in a vector database can be given one without fetching the page again.
"""

from collections.abc import Iterable, Sequence
from dataclasses import replace
from itertools import groupby

from sage.graph.markdown import parse_sections
from sage.models import Chunk

_JOIN = "\n\n"


def with_sections(chunks: Sequence[Chunk]) -> list[Chunk]:
    """One page's chunks, in document order, each with the heading path it starts under."""
    if not chunks:
        return []
    # A chunk's text is stripped, so the joined page starts at its first section and the
    # sections' texts add up to it: their lengths are their offsets.
    sections = parse_sections(_JOIN.join(chunk.text for chunk in chunks))
    out: list[Chunk] = []
    index, section_end, chunk_start = 0, len(sections[0].text), 0
    for chunk in chunks:
        while chunk_start >= section_end and index + 1 < len(sections):
            index += 1
            section_end += len(sections[index].text)
        out.append(replace(chunk, section=" > ".join(sections[index].path)))
        chunk_start += len(chunk.text) + len(_JOIN)
    return out


def with_sections_by_page(chunks: Iterable[Chunk]) -> list[Chunk]:
    """`with_sections` for chunks of many pages in any order."""
    ordered = sorted(chunks, key=lambda chunk: (chunk.source_url, chunk.position))
    return [
        chunk
        for _, page in groupby(ordered, key=lambda chunk: chunk.source_url)
        for chunk in with_sections(list(page))
    ]
