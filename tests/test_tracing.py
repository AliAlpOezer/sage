"""Tracing: the real Langfuse SDK, exporting to memory instead of the network."""

import json

import pytest
from langfuse import Langfuse
from langfuse._client.attributes import LangfuseOtelSpanAttributes as A
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from sage import factory, service
from sage.adapters.chat_generator import _usage
from sage.adapters.neo4j_store import _trace_params
from sage.adapters.tracing import LangfuseTracer, NoopTracer
from sage.config import Settings, _default_tracer
from sage.models import Chunk, ScoredChunk

_EXPORTER = InMemorySpanExporter()
_CLIENT = Langfuse(
    public_key="pk-lf-test",
    secret_key="sk-lf-test",
    base_url="http://127.0.0.1:9",  # never contacted: spans go to the exporter
    span_exporter=_EXPORTER,
    tracer_provider=TracerProvider(),
)


@factory.register_tracer("memory-test")
def _memory_tracer(settings: Settings) -> LangfuseTracer:
    return LangfuseTracer(settings, client=_CLIENT)


@factory.register_strategy("one-hit-test")
class OneHitStrategy:
    def __init__(self, settings: Settings):
        self.tracer = factory.make_tracer(settings)

    def retrieve(self, question: str, k: int) -> list[ScoredChunk]:
        with self.tracer.observe("inner-step"):
            text, url = "passage", "https://x/1.md"
            chunk = Chunk(id=Chunk.make_id(url, text), text=text, source_url=url, title="t", position=0)
            return [ScoredChunk(chunk=chunk, score=0.9)]


@factory.register_generator("constant-test")
class ConstantGenerator:
    def __init__(self, settings: Settings):
        pass

    def generate(self, question, context):
        return "the answer [1]"


@pytest.fixture
def spans():
    _EXPORTER.clear()

    def finished():
        _CLIENT.flush()
        return {s.name: s for s in _EXPORTER.get_finished_spans()}

    return finished


def _settings(**overrides) -> Settings:
    fields = {"tracer": "memory-test", "strategy": "one-hit-test", "generator": "constant-test"}
    return Settings(**(fields | overrides))


def test_answer_is_one_trace_with_nested_steps(spans):
    result = service.answer("what?", k=1, settings=_settings(), session_id="eval:x", tags=("eval",))

    got = spans()
    root, retrieve, inner = got["sage.answer"], got["retrieve"], got["inner-step"]
    assert {s.context.trace_id for s in got.values()} == {root.context.trace_id}
    assert retrieve.parent.span_id == root.context.span_id
    assert inner.parent.span_id == retrieve.context.span_id
    assert retrieve.attributes[A.OBSERVATION_TYPE] == "retriever"
    assert root.attributes[A.TRACE_SESSION_ID] == "eval:x"
    assert set(root.attributes[A.TRACE_TAGS]) == {"eval", "strategy:one-hit-test"}
    assert result.trace_id == format(root.context.trace_id, "032x")


def test_steps_outside_a_trace_record_nothing(spans):
    tracer = factory.make_tracer(_settings())
    with tracer.observe("orphan") as step:
        step.update(output="ignored")
    assert spans() == {}
    assert tracer.current_trace_id() is None


def test_an_error_marks_the_step_and_propagates(spans):
    tracer = factory.make_tracer(_settings())
    with pytest.raises(ValueError, match="boom"), tracer.trace("t"), tracer.observe("failing"):
        raise ValueError("boom")
    failing = spans()["failing"]
    assert failing.attributes[A.OBSERVATION_LEVEL] == "ERROR"
    assert failing.attributes[A.OBSERVATION_STATUS_MESSAGE] == "ValueError: boom"


def test_noop_tracer_has_no_trace_id():
    result = service.answer("what?", k=1, settings=_settings(tracer="none"))
    assert result.trace_id is None
    assert isinstance(factory.make_tracer(_settings(tracer="none")), NoopTracer)


@pytest.mark.parametrize(
    ("environ", "expected"),
    [
        ({"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": "sk"}, "langfuse"),
        ({"LANGFUSE_PUBLIC_KEY": "pk"}, "none"),
        ({"LANGFUSE_PUBLIC_KEY": "pk", "LANGFUSE_SECRET_KEY": " "}, "none"),
        ({}, "none"),
    ],
)
def test_tracing_turns_on_only_with_both_keys(environ, expected):
    assert _default_tracer(environ) == expected


def test_usage_maps_openai_counts_and_openrouter_cost():
    body = {
        "model": "google/gemma-4:free",
        "usage": {"prompt_tokens": 12, "completion_tokens": 5, "total_tokens": 17, "cost": 0.0},
    }
    assert _usage(body) == {
        "usage_details": {"input": 12, "output": 5, "total": 17},
        "cost_details": {"total": 0.0},
        "model": "google/gemma-4:free",
    }
    assert _usage({}) == {}


def test_generation_records_model_and_usage(spans):
    from sage.adapters.chat_generator import _ChatGenerator

    class Canned(_ChatGenerator):
        url, model, max_tokens = "http://unused", "auto/best-free", 100
        tracer = factory.make_tracer(_settings())

        def _client(self):
            import httpx

            body = {
                "model": "upstream/model",
                "choices": [{"message": {"content": "hi"}}],
                "usage": {"prompt_tokens": 3, "completion_tokens": 1},
            }
            return httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))

    with Canned.tracer.trace("t"):
        assert Canned().complete("sys", "user") == "hi"
    generation = spans()["chat-completion"]
    assert generation.attributes[A.OBSERVATION_TYPE] == "generation"
    assert generation.attributes[A.OBSERVATION_MODEL] == "upstream/model"
    assert json.loads(generation.attributes[A.OBSERVATION_USAGE_DETAILS]) == {"input": 3, "output": 1}


def test_vectors_are_shortened_in_traced_query_params():
    params = {"vector": [0.1] * 1536, "k": 10, "keys": ["a", "b"]}
    assert _trace_params(params) == {"vector": "<vector of 1536>", "k": 10, "keys": ["a", "b"]}
