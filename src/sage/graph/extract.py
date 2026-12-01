"""LLM entity extraction: snapshot chunks -> entity/relation records in a disk cache.

The extractor only writes the cache; `sage.graph.build extracted` loads it into Neo4j
(graph.md G13). A run can stop anywhere (quota, crash, Ctrl-C) and the next run picks
up where it left off: a record is appended as soon as its call returns, and one is
reused only if its chunk text, model and prompt version all still match.

    SAGE_SNAPSHOT=langchain-2026-11-16 uv run python -m sage.graph.extract [--limit N]

One call covers up to `extract_batch` consecutive chunks of one page (G24), so the
model sees what "it" or "this class" in a chunk refers to, and the corpus fits the free
tier's daily request cap in about a day and a half instead of five. Every record
still belongs to exactly one chunk.
"""

import argparse
import hashlib
import json
import logging
import re
import threading
import time
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sage.config import Settings
from sage.graph.schema import ENTITY_TYPES
from sage.models import Chunk, Page
from sage.ports import ChatModel, Chunker, ModelQuotaExhausted

log = logging.getLogger(__name__)

# Bump when the prompt or the parsing rules change: older records are then re-extracted.
PROMPT_VERSION = "entities-v1"
MAX_ENTITIES = 15
MAX_RELATIONS = 15
NAME_CHARS = 120
DESCRIPTION_CHARS = 300
# A quota refusal is retried after these waits (per-minute limits clear), then the run stops.
QUOTA_WAITS = (60, 120)
# This many failed calls in a row stops the run: the model or network is down, not one batch.
MAX_CONSECUTIVE_FAILURES = 5

SYSTEM = f"""\
You extract a knowledge graph from excerpts of the LangChain documentation.

For each numbered excerpt, list the entities it names and the relations between them
that the excerpt itself states or shows.

Entities are named things a reader could look up. Allowed types:
- class: a class, e.g. ChatOpenAI, StateGraph, ToolMessage
- function: a function or method, e.g. create_agent, invoke, add_edge
- parameter: a named argument, field, setting or environment variable, e.g. checkpointer
- module: a package or module, e.g. langchain-openai, langgraph.prebuilt
- product: a product or service of the LangChain ecosystem, e.g. LangGraph, LangSmith
- integration: a third-party provider, model, database or tool, e.g. OpenAI, Pinecone
- concept: a named technique or idea, e.g. tool calling, short-term memory, streaming

Rules:
- Name code identifiers exactly as spelled, without backticks or a trailing "()".
- Skip generic words (example, code, user, data) and variables that only exist in an
  example's code.
- description: one short sentence about the entity, taken from the excerpt.
- A relation connects two entities of the same excerpt. predicate: a short
  lower_snake_case verb phrase, e.g. subclass_of, accepts_parameter, returns, part_of,
  integrates_with, replaces, configures, uses.
- At most {MAX_ENTITIES} entities and {MAX_RELATIONS} relations per excerpt; keep the most important.
- An excerpt with nothing worth extracting gets empty lists.

Reply with JSON only, no prose, in exactly this shape:
{{"excerpts": [{{"excerpt": 1, "entities": [{{"name": "...", "type": "...", "description": "..."}}],
"relations": [{{"source": "...", "target": "...", "predicate": "..."}}]}}]}}"""


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


def entity_key(name: str) -> str:
    """The resolution key (G26): case, backticks, `()`, and `_`/`-`/space runs ignored."""
    name = name.strip().strip("`").removesuffix("()").casefold()
    return re.sub(r"[\s_\-]+", " ", name).strip()


def _predicate(value: Any) -> str:
    words = re.sub(r"[^a-z0-9]+", "_", str(value or "").casefold()).strip("_")
    return words[:60] or "related_to"


@dataclass(frozen=True)
class Record:
    """What extraction found in one chunk, or why it failed."""

    chunk_id: str
    text_sha256: str
    model: str
    prompt_version: str
    entities: tuple[Mapping[str, str], ...] = ()  # name, type, description
    relations: tuple[
        Mapping[str, str], ...
    ] = ()  # source, target, predicate (entity names)
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error

    def cache_key(self) -> tuple[str, str, str, str]:
        return (self.chunk_id, self.text_sha256, self.model, self.prompt_version)


def clean(raw: Mapping[str, Any]) -> tuple[tuple[dict, ...], tuple[dict, ...]]:
    """Validate one excerpt's entities and relations; drop what does not fit (G25).

    An unknown type becomes `concept`. Entities are de-duplicated by key, the first
    spelling kept. A relation survives only if both ends are entities of this excerpt.
    """
    entities: dict[str, dict] = {}
    for item in raw.get("entities") or []:
        if not isinstance(item, Mapping):
            continue
        name = str(item.get("name") or "").strip().strip("`").removesuffix("()").strip()
        key = entity_key(name)
        if not key or len(name) > NAME_CHARS or key in entities:
            continue
        kind = str(item.get("type") or "").strip().casefold()
        entities[key] = {
            "name": name,
            "type": kind if kind in ENTITY_TYPES else "concept",
            "description": str(item.get("description") or "").strip()[
                :DESCRIPTION_CHARS
            ],
        }
    relations: dict[tuple[str, str, str], dict] = {}
    for item in raw.get("relations") or []:
        if not isinstance(item, Mapping):
            continue
        source, target = (
            entity_key(str(item.get("source") or "")),
            entity_key(str(item.get("target") or "")),
        )
        if source not in entities or target not in entities or source == target:
            continue
        predicate = _predicate(item.get("predicate"))
        relations.setdefault(
            (source, target, predicate),
            {
                "source": entities[source]["name"],
                "target": entities[target]["name"],
                "predicate": predicate,
            },
        )
    return tuple(entities.values())[:MAX_ENTITIES], tuple(relations.values())[
        :MAX_RELATIONS
    ]


def parse_reply(
    reply: str, count: int
) -> dict[int, tuple[tuple[dict, ...], tuple[dict, ...]]]:
    """Excerpt number (1-based) -> (entities, relations); raises ValueError if unreadable.

    Fences and prose around the JSON are tolerated. Excerpts missing from the reply are
    missing from the result; the caller marks those chunks failed.
    """
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        raise ValueError("the reply holds no JSON object")
    try:
        body = json.loads(reply[start : end + 1])
    except json.JSONDecodeError as exc:
        raise ValueError(f"the reply is not valid JSON: {exc.msg}") from None
    items = body.get("excerpts") if isinstance(body, Mapping) else None
    if not isinstance(items, list):
        raise ValueError('the reply has no "excerpts" list')  # noqa: TRY004 - a bad reply, not a bad call
    found = {}
    for item in items:
        if not isinstance(item, Mapping):
            continue
        try:
            number = int(item.get("excerpt"))
        except (TypeError, ValueError):
            continue
        if 1 <= number <= count and number not in found:
            found[number] = clean(item)
    return found


def prompt(page: Page, chunks: Sequence[Chunk]) -> str:
    parts = [f"Page: {page.title} ({page.url})"]
    parts += [f"[Excerpt {i}]\n{chunk.text}" for i, chunk in enumerate(chunks, start=1)]
    return "\n\n".join(parts)


# --- the cache ---------------------------------------------------------------
def read_cache(path: Path) -> dict[tuple[str, str, str, str], Record]:
    """Latest record per cache key. A torn last line (crash mid-write) is skipped."""
    records: dict[tuple[str, str, str, str], Record] = {}
    if not path.exists():
        return records
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                data = json.loads(line)
            except json.JSONDecodeError:
                continue
            record = Record(
                chunk_id=data["chunk_id"],
                text_sha256=data["text_sha256"],
                model=data["model"],
                prompt_version=data["prompt_version"],
                entities=tuple(data.get("entities", ())),
                relations=tuple(data.get("relations", ())),
                error=data.get("error", ""),
            )
            records[record.cache_key()] = record
    return records


class CacheWriter:
    """Appends records as JSON lines; safe to call from several worker threads."""

    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = path
        self.lock = threading.Lock()

    def write(self, records: Iterable[Record]) -> None:
        stamp = datetime.now(UTC).isoformat(timespec="seconds")
        lines = "".join(
            json.dumps(
                {
                    "chunk_id": r.chunk_id,
                    "text_sha256": r.text_sha256,
                    "model": r.model,
                    "prompt_version": r.prompt_version,
                    "entities": list(r.entities),
                    "relations": list(r.relations),
                    **({"error": r.error} if r.error else {}),
                    "extracted_at": stamp,
                },
                ensure_ascii=False,
            )
            + "\n"
            for r in records
        )
        with self.lock, self.path.open("a", encoding="utf-8") as f:
            f.write(lines)


# --- the run -----------------------------------------------------------------
def corpus_chunks(pages: Sequence[Page], chunker: Chunker) -> list[tuple[Page, Chunk]]:
    """Every chunk in page order, cut by the vector arm's chunker (G16)."""
    return [(page, chunk) for page in pages for chunk in chunker.chunk(page)]


def batches(
    todo: Sequence[tuple[Page, Chunk]], size: int
) -> Iterator[tuple[Page, list[Chunk]]]:
    """Runs of up to `size` consecutive chunks that share a page."""
    run: list[Chunk] = []
    page: Page | None = None
    for item_page, chunk in todo:
        if run and (item_page is not page or len(run) == size):
            yield page, run  # type: ignore[misc]
            run = []
        page = item_page
        run.append(chunk)
    if run:
        yield page, run  # type: ignore[misc]


def extract_batch(
    model: ChatModel, model_name: str, page: Page, chunks: Sequence[Chunk]
) -> list[Record]:
    """One call for `chunks`. Raises `ModelQuotaExhausted`; any other failure is recorded."""

    def record(chunk: Chunk, entities=(), relations=(), error="") -> Record:
        return Record(
            chunk.id,
            text_hash(chunk.text),
            model_name,
            PROMPT_VERSION,
            entities,
            relations,
            error,
        )

    try:
        found = parse_reply(model.complete(SYSTEM, prompt(page, chunks)), len(chunks))
    except ModelQuotaExhausted:
        raise
    except Exception as exc:  # noqa: BLE001 - recorded and retried on the next run
        return [
            record(chunk, error=f"{type(exc).__name__}: {exc}"[:500])
            for chunk in chunks
        ]
    return [
        record(chunk, *found[i])
        if i in found
        else record(chunk, error="missing from the reply")
        for i, chunk in enumerate(chunks, start=1)
    ]


@dataclass(frozen=True)
class RunReport:
    total: int  # chunks in the snapshot
    cached: int  # already extracted before this run
    extracted: int  # extracted by this run
    failed: int  # failed in this run (retried next run)
    stopped: str  # why the run stopped early, or ""

    @property
    def done(self) -> int:
        return self.cached + self.extracted


def run(
    items: Sequence[tuple[Page, Chunk]],
    model: ChatModel,
    model_name: str,
    cache_path: Path,
    *,
    batch_size: int,
    concurrency: int,
    limit: int | None = None,
    sleep: Callable[[float], None] = time.sleep,
) -> RunReport:
    """Extract every chunk of `items` that has no successful record yet."""
    cache = read_cache(cache_path)

    def has_record(chunk: Chunk) -> bool:
        found = cache.get((chunk.id, text_hash(chunk.text), model_name, PROMPT_VERSION))
        return found is not None and found.ok

    unique = list({chunk.id: (page, chunk) for page, chunk in items}.values())
    todo = [(page, chunk) for page, chunk in unique if not has_record(chunk)]
    work = list(batches(todo, batch_size))[:limit]
    writer = CacheWriter(cache_path)
    state = {"extracted": 0, "failed": 0, "consecutive": 0, "stopped": ""}
    lock = threading.Lock()

    def one(page: Page, chunks: list[Chunk]) -> None:
        if state["stopped"]:
            return
        for wait in (*QUOTA_WAITS, None):
            try:
                records = extract_batch(model, model_name, page, chunks)
                break
            except ModelQuotaExhausted as exc:
                if wait is None or state["stopped"]:
                    with lock:
                        state["stopped"] = state["stopped"] or f"quota: {exc}"[:300]
                    return
                log.warning("quota refusal, retrying in %ss: %s", wait, str(exc)[:200])
                sleep(wait)
        writer.write(records)
        with lock:
            good = sum(r.ok for r in records)
            state["extracted"] += good
            state["failed"] += len(records) - good
            state["consecutive"] = 0 if good else state["consecutive"] + 1
            if (
                state["consecutive"] >= MAX_CONSECUTIVE_FAILURES
                and not state["stopped"]
            ):
                state["stopped"] = (
                    f"{MAX_CONSECUTIVE_FAILURES} failed calls in a row; last: {records[0].error}"
                )

    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as pool:
        for future in [pool.submit(one, page, chunks) for page, chunks in work]:
            future.result()

    return RunReport(
        total=len(unique),
        cached=len(unique) - len(todo),
        extracted=state["extracted"],
        failed=state["failed"],
        stopped=state["stopped"],
    )


def extraction_model(settings: Settings) -> ChatModel:
    from sage.factory import make_chat_model

    return make_chat_model(
        replace(
            settings,
            generation_model=settings.resolved_extract_model,
            generation_max_tokens=settings.extract_max_tokens,
        )
    )


def main() -> None:
    from sage.factory import make_chunker
    from sage.snapshot import load_snapshot

    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--limit", type=int, default=None, help="stop after this many calls"
    )
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )

    settings = Settings.from_env()
    if not settings.snapshot:
        raise SystemExit(
            "extraction reads a frozen snapshot (graph.md invariant 4): set SAGE_SNAPSHOT"
        )
    items = corpus_chunks(load_snapshot(settings.snapshot), make_chunker(settings))
    model_name = settings.resolved_extract_model
    report = run(
        items,
        extraction_model(settings),
        model_name,
        Path(settings.extract_cache),
        batch_size=settings.extract_batch,
        concurrency=settings.extract_concurrency,
        limit=args.limit,
    )
    print(
        f"{model_name} / {PROMPT_VERSION}: {report.done} of {report.total} chunks extracted "
        f"({report.extracted} this run, {report.failed} failed and retried next run)"
    )
    if report.stopped:
        print(f"stopped early - {report.stopped}\nrerun the same command to continue")
    elif report.done == report.total:
        print("complete: load it with  uv run python -m sage.graph.build extracted")


if __name__ == "__main__":
    main()
