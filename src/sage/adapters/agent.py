"""RetrievalStrategy adapter: `agent`, several searches for one question.

A question about two things often has no single query that reaches both pages. So:

1. Search the question as asked with the first tool.
2. Show the model what was found and ask which searches are still missing, each with the
   tool that suits it. Repeat up to `agent_rounds` times; an empty list ends the loop.
3. Merge every result list by RRF, so each search puts its best chunk forward.

The tools are the other strategies (`agent_tools`). This is the one strategy that composes
others (graph.md G30); each tool still answers from its own store and still raises when that
store is down.
"""

import json
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from sage.adapters.rrf import fuse
from sage.config import Settings
from sage.factory import make_chat_model, make_strategy, register_strategy
from sage.models import ScoredChunk
from sage.ports import EmptyCompletion

log = logging.getLogger(__name__)

TOOLS = {
    "vector": "keyword and semantic search; returns the passages closest to one specific topic",
    "graph-local": (
        "search that also follows the documentation's links, neighbouring sections and shared "
        "code names; for how two features work together"
    ),
    "text2cypher": (
        "a query over the documentation's structure (pages, sections, links, code names); for "
        "counts, lists and 'which pages' questions, never for explanations"
    ),
}
_SNIPPET_CHARS = 240

_SYSTEM = """\
You find documentation passages that together answer a question. You do not answer it.

You see the question and what the searches so far returned. Decide what is still missing:
- Split the question into the separate facts it needs. A fact is covered only if a returned
  passage states it, not if a passage merely mentions the topic.
- For each uncovered fact write one search: a short, specific phrase using the names the
  documentation would use. Never repeat or paraphrase a search already made.
- If every fact is covered, return an empty list. Most single-fact questions need nothing more.

Tools:
{tools}

Reply with JSON only: {{"searches": [{{"tool": "...", "query": "..."}}]}}, at most {limit} searches."""


@dataclass(frozen=True)
class Search:
    tool: str
    query: str


def parse_searches(reply: str, tools: Sequence[str], limit: int) -> list[Search]:
    """The searches a reply asks for; raises ValueError if it holds no readable list."""
    try:
        # Only the first object counts: models add prose, or a second object, after it.
        body, _ = json.JSONDecoder().raw_decode(reply[max(0, reply.find("{")) :])
    except json.JSONDecodeError as exc:
        raise ValueError(f"the reply is not valid JSON: {exc.msg}") from None
    items = body.get("searches") if isinstance(body, Mapping) else None
    if not isinstance(items, list):
        raise ValueError('the reply has no "searches" list')  # noqa: TRY004 - a bad reply, not a bad call
    searches = [
        Search(item["tool"], item["query"].strip())
        for item in items
        if isinstance(item, Mapping)
        and item.get("tool") in tools
        and isinstance(item.get("query"), str)
        and item["query"].strip()
    ]
    return searches[:limit]


def _describe(search: Search, hits: Sequence[ScoredChunk]) -> str:
    lines = [f'Search ({search.tool}): "{search.query}"']
    for hit in hits:
        chunk = hit.chunk
        where = " > ".join(filter(None, (chunk.title, chunk.section)))
        lines.append(f"- [{where}] {' '.join(chunk.text.split())[:_SNIPPET_CHARS]}")
    return "\n".join(lines) if hits else f"{lines[0]}\n- nothing found"


@register_strategy("agent")
class AgentStrategy:
    def __init__(self, settings: Settings):
        unknown = [name for name in settings.agent_tools if name not in TOOLS]
        if unknown or not settings.agent_tools:
            raise ValueError(f"SAGE_AGENT_TOOLS takes one or more of {', '.join(TOOLS)}; got {unknown}")
        self.settings = settings
        self.model = make_chat_model(replace(settings, generation_max_tokens=settings.agent_max_tokens))
        self.tools = {
            name: make_strategy(replace(settings, strategy=name)) for name in settings.agent_tools
        }
        self.system = _SYSTEM.format(
            tools="\n".join(f"- {name}: {TOOLS[name]}" for name in self.tools),
            limit=settings.agent_searches,
        )

    def retrieve(self, question: str, k: int) -> list[ScoredChunk]:
        pending = [Search(self.settings.agent_tools[0], question)]
        found: dict[Search, list[ScoredChunk]] = {}
        for round_ in range(self.settings.agent_rounds + 1):
            for search in pending:
                found[search] = self.tools[search.tool].retrieve(search.query, k)
            if round_ == self.settings.agent_rounds:
                break
            pending = [search for search in self._missing(question, found) if search not in found]
            if not pending:
                break
        log.info("agent searches: %s", [f"{s.tool}: {s.query}" for s in found])

        chunk_of = {hit.chunk.id: hit.chunk for hits in found.values() for hit in hits}
        merged = fuse([[hit.chunk.id for hit in hits] for hits in found.values()])
        return [ScoredChunk(chunk=chunk_of[id_], score=score) for id_, score in merged[:k]]

    def _missing(self, question: str, found: Mapping[Search, Sequence[ScoredChunk]]) -> list[Search]:
        results = "\n\n".join(_describe(search, hits) for search, hits in found.items())
        try:
            reply = self.model.complete(self.system, f"Question: {question}\n\n{results}")
            return parse_searches(reply, list(self.tools), self.settings.agent_searches)
        except (ValueError, EmptyCompletion) as exc:
            # What was found so far is still a valid result; only further searches are lost.
            log.warning("agent stopped searching, unusable reply: %s", exc)
            return []
