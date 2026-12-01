"""Programmatic query loop shared by the CLI and the HTTP API.

`answer()` runs the configured RetrievalStrategy (`settings.strategy`), arranges its
chunks, and generates, returning the text plus the structured source list (numbered
to match the inline [n] citations the generator emits). Each source carries its chunk
`text` so the UI's inspector panel can show what was actually retrieved, and the
answer names the strategy that produced it.

Each call is one trace (`Tracer` port): retrieval, then generation, as its steps. The
answer carries the trace id so a caller can attach scores to it later.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from sage.assembly import arrange
from sage.config import Settings
from sage.factory import make_generator, make_strategy, make_tracer
from sage.models import trace_view
from sage.ports import EmptyIndex

__all__ = ["Answer", "EmptyIndex", "Source", "answer"]


@dataclass(frozen=True)
class Source:
    n: int  # matches the inline [n] citation in the answer
    title: str
    url: str
    score: float
    text: str


@dataclass(frozen=True)
class Answer:
    answer: str
    sources: list[Source]
    strategy: str  # the RetrievalStrategy that produced the context
    trace_id: str | None = None  # None when tracing is off


def answer(
    question: str,
    k: int | None = None,
    settings: Settings | None = None,
    *,
    session_id: str | None = None,
    tags: Iterable[str] = (),
) -> Answer:
    settings = settings or Settings.from_env()
    k = k or settings.top_k
    tracer = make_tracer(settings)
    with tracer.trace(
        "sage.answer",
        input={"question": question, "k": k},
        session_id=session_id,
        tags=(f"strategy:{settings.strategy}", *tags),
        metadata={
            "strategy": settings.strategy,
            "generator": settings.generator,
            "corpus": settings.snapshot or settings.collection,
        },
    ) as trace:
        strategy = make_strategy(settings)
        generator = make_generator(settings)

        with tracer.observe(
            "retrieve", kind="retriever", input=question, metadata={"strategy": settings.strategy, "k": k}
        ) as step:
            hits = strategy.retrieve(question, k)
            step.update(output=trace_view(hits))
        context = arrange(hits, order=settings.assembly_order)
        text = generator.generate(question, context)
        trace.update(output=text)
        trace_id = tracer.current_trace_id()

    sources = [
        Source(
            n=i,
            title=s.chunk.title,
            url=s.chunk.source_url,
            score=s.score,
            text=s.chunk.text,
        )
        for i, s in enumerate(context, start=1)
    ]
    return Answer(answer=text, sources=sources, strategy=settings.strategy, trace_id=trace_id)
