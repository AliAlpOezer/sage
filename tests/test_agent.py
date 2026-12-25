import json

import pytest

from sage.adapters import agent
from sage.adapters.agent import AgentStrategy, Search, parse_searches
from sage.config import Settings
from sage.models import Chunk, ScoredChunk
from sage.ports import EmptyCompletion


def _hit(name: str) -> ScoredChunk:
    return ScoredChunk(Chunk(name, f"about {name}", f"u/{name}", name.title(), 0), 0.5)


def _asks(*searches: tuple[str, str]) -> str:
    return json.dumps({"searches": [{"tool": tool, "query": query} for tool, query in searches]})


class FakeTool:
    def __init__(self, results: dict[str, list[str]]):
        self.results = results
        self.queries: list[str] = []

    def retrieve(self, question, k):
        self.queries.append(question)
        return [_hit(name) for name in self.results.get(question, [])][:k]


class FakeModel:
    def __init__(self, replies: list[str]):
        self.replies = iter(replies)
        self.prompts: list[str] = []

    def complete(self, system, user):
        self.prompts.append(user)
        return next(self.replies)


@pytest.fixture
def build(monkeypatch):
    def _build(replies: list[str], tools: dict[str, FakeTool], **settings):
        model = FakeModel(replies)
        monkeypatch.setattr(agent, "make_chat_model", lambda s: model)
        monkeypatch.setattr(agent, "make_strategy", lambda s: tools[s.strategy])
        return AgentStrategy(Settings(strategy="agent", agent_tools=tuple(tools), **settings)), model

    return _build


def _ids(hits: list[ScoredChunk]) -> list[str]:
    return [hit.chunk.id for hit in hits]


def test_a_second_search_brings_in_the_page_the_question_missed(build):
    tool = FakeTool({"supervisor and streaming": ["a", "b", "c"], "streaming": ["s", "t"]})
    strategy, model = build([_asks(("vector", "streaming")), _asks()], {"vector": tool})
    assert _ids(strategy.retrieve("supervisor and streaming", 3)) == ["a", "s", "b"]
    assert "about a" in model.prompts[0]


def test_no_missing_fact_means_the_plain_result(build):
    tool = FakeTool({"q": ["a", "b"]})
    strategy, model = build([_asks()], {"vector": tool})
    assert _ids(strategy.retrieve("q", 2)) == ["a", "b"]
    assert tool.queries == ["q"]
    assert len(model.prompts) == 1


def test_rounds_bound_the_model_calls(build):
    tool = FakeTool({})
    replies = [_asks(("vector", f"q{i}")) for i in range(9)]
    strategy, model = build(replies, {"vector": tool}, agent_rounds=2)
    strategy.retrieve("q", 2)
    assert len(model.prompts) == 2
    assert tool.queries == ["q", "q0", "q1"]


def test_a_repeated_search_is_not_run_again(build):
    tool = FakeTool({"q": ["a"]})
    strategy, _ = build([_asks(("vector", "q"))], {"vector": tool})
    strategy.retrieve("q", 1)
    assert tool.queries == ["q"]


def test_an_unusable_reply_keeps_what_was_found(build):
    strategy, _ = build(["I think it is fine."], {"vector": FakeTool({"q": ["a"]})})
    assert _ids(strategy.retrieve("q", 1)) == ["a"]


def test_a_model_that_only_thinks_keeps_what_was_found(build):
    strategy, model = build([], {"vector": FakeTool({"q": ["a"]})})

    def complete(system, user):
        raise EmptyCompletion("length")

    model.complete = complete
    assert _ids(strategy.retrieve("q", 1)) == ["a"]


def test_text_or_a_second_object_after_the_reply_is_ignored():
    first = _asks(("vector", "a"))
    for tail in (_asks(("vector", "b")), "\nThat covers {everything}."):
        assert parse_searches(first + tail, ["vector"], 5) == [Search("vector", "a")]


def test_the_model_picks_the_tool(build):
    graph = FakeTool({"count pages": ["n"]})
    tools = {"vector": FakeTool({"q": ["a"]}), "text2cypher": graph}
    strategy, _ = build([_asks(("text2cypher", "count pages")), _asks()], tools)
    assert _ids(strategy.retrieve("q", 2)) == ["a", "n"]


def test_a_tool_that_is_down_raises(build):
    class Down:
        def retrieve(self, question, k):
            raise ConnectionError("paused")

    strategy, _ = build([_asks(("graph-local", "x"))], {"vector": FakeTool({}), "graph-local": Down()})
    with pytest.raises(ConnectionError):
        strategy.retrieve("q", 1)


def test_unknown_tools_are_refused():
    with pytest.raises(ValueError, match="SAGE_AGENT_TOOLS"):
        AgentStrategy(Settings(agent_tools=("magic",)))


def test_parse_searches_drops_what_it_cannot_run():
    reply = "```json\n" + _asks(("vector", " a "), ("magic", "b"), ("vector", ""), ("vector", "c")) + "\n```"
    assert parse_searches(reply, ["vector"], 5) == [Search("vector", "a"), Search("vector", "c")]
    assert parse_searches(reply, ["vector"], 1) == [Search("vector", "a")]
    with pytest.raises(ValueError):
        parse_searches('{"queries": []}', ["vector"], 5)
