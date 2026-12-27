import json

import httpx
import pytest

from sage.adapters import focused
from sage.adapters.chat_generator import OpenRouterGenerator
from sage.adapters.focused import FocusedStrategy, parse_selection
from sage.config import Settings
from sage.models import Chunk, ScoredChunk
from sage.ports import EmptyCompletion, EmptyIndex, ModelQuotaExhausted


def _hit(name: str) -> ScoredChunk:
    return ScoredChunk(Chunk(name, f"about {name}", f"u/{name}", name.title(), 0), 0.5)


def _plan(*queries: str) -> str:
    return json.dumps({"queries": queries})


def _picks(*passages: int | None) -> str:
    return json.dumps({"needs": [{"info": "?", "passage": p} for p in passages]})


BUSY = ModelQuotaExhausted("rate-limited")
OFFLINE = httpx.ConnectError("offline")


class FakeIndex:
    """Embedder, store, keyword search and reranker over one query -> names table."""

    def __init__(self, dense: dict[str, str], sparse: dict[str, str]):
        self.dense, self.sparse = dense, sparse
        self.depths: list[int] = []

    async def embed(self, texts):
        return list(texts)

    def search(self, query, k):
        self.depths.append(k)
        return [_hit(name) for name in self.dense.get(query, "")]

    def count(self):
        return len(self.dense)

    def rerank(self, question, hits):
        return sorted(hits, key=lambda hit: hit.chunk.id)


class FakeKeywords:
    def __init__(self, index: FakeIndex):
        self.index = index

    def search(self, query, k):
        return [_hit(name) for name in self.index.sparse.get(query, "")]


class FakeModel:
    def __init__(self, replies):
        self.replies = iter(replies)
        self.prompts: list[str] = []

    def complete(self, system, user):
        self.prompts.append(user)
        reply = next(self.replies)
        if isinstance(reply, Exception):
            raise reply
        return reply


@pytest.fixture
def build(monkeypatch):
    def _build(replies, dense, sparse=None, **settings):
        index, model = FakeIndex(dense, sparse or {}), FakeModel(replies)
        for name in ("make_embedder", "make_vector_store", "make_reranker"):
            monkeypatch.setattr(focused, name, lambda s: index)
        monkeypatch.setattr(focused, "make_sparse_retriever", lambda s: FakeKeywords(index))
        monkeypatch.setattr(focused, "make_chat_model", lambda s: model)
        return FocusedStrategy(Settings(sparse_retriever="bm25", **settings)), index, model

    return _build


def _ids(hits):
    return "".join(hit.chunk.id for hit in hits)


def test_only_the_chosen_passages_come_back_in_the_order_of_the_needs(build):
    strategy, _, model = build([_plan(), _picks(3, 1, 3, None)], {"q": "abcd"})
    assert _ids(strategy.retrieve("q", 5)) == "ca"
    assert "[1] A\nabout a" in model.prompts[1]


def test_planned_searches_add_candidates_of_both_kinds(build):
    strategy, index, _ = build(
        [_plan("returns a graph"), _picks(1, 2, 3, 4)],
        {"q": "a", "returns a graph": "b"},
        {"q": "ac", "returns a graph": "d"},
    )
    assert _ids(strategy.retrieve("q", 5)) == "abcd"
    assert index.depths == [30, 20]


def test_k_is_a_ceiling(build):
    strategy, *_ = build([_plan(), _picks(1, 2, 3)], {"q": "abc"})
    assert _ids(strategy.retrieve("q", 2)) == "ab"


@pytest.mark.parametrize("plan", ["no json", EmptyCompletion("cut off"), '{"queries": "x"}', BUSY])
def test_without_a_plan_the_question_is_searched_alone(build, plan):
    strategy, index, _ = build([plan, _picks(2)], {"q": "ab"})
    assert _ids(strategy.retrieve("q", 5)) == "b"
    assert index.depths == [30]


@pytest.mark.parametrize("first", ["[]", OFFLINE, BUSY, _picks(None), _picks(99)])
def test_the_next_model_is_asked_when_one_picks_nothing(build, first):
    strategy, *_ = build([_plan(), first, _picks(4)], {"q": "abcde"}, focus_model="a, b")
    assert _ids(strategy.retrieve("q", 5)) == "d"


def test_without_a_reranker_passages_found_by_several_searches_come_first(build, monkeypatch):
    strategy, index, _ = build([_plan("p"), _picks(1, 2)], {"q": "abc", "p": "c"}, {"p": "c"})
    monkeypatch.setattr(index, "rerank", lambda q, hits: (_ for _ in ()).throw(BUSY))
    assert _ids(strategy.retrieve("q", 5)) == "ca"


@pytest.mark.parametrize("selection", ["[]", OFFLINE, BUSY, _picks(None), _picks(99)])
def test_without_a_selection_the_best_ranked_passages_come_back(build, selection):
    strategy, *_ = build([_plan(), selection], {"q": "abcde"})
    assert _ids(strategy.retrieve("q", 5)) == "abc"


def test_zero_queries_skips_the_planning_call(build):
    strategy, _, model = build([_picks(1)], {"q": "a"}, focus_queries=0)
    assert _ids(strategy.retrieve("q", 5)) == "a"
    assert len(model.prompts) == 1


def test_an_empty_store_says_so(build):
    strategy, *_ = build([], {})
    with pytest.raises(EmptyIndex):
        strategy.retrieve("q", 5)


def test_selection_ignores_what_is_not_a_passage_number():
    reply = '{"needs": [{"passage": true}, {"passage": "2"}, {"passage": 0}, {"passage": 2}, 7]}'
    assert parse_selection(reply, 3) == [1]


def test_backup_models_travel_with_the_request(monkeypatch):
    seen = []
    monkeypatch.setattr(focused, "make_chat_model", lambda s: seen.append(OpenRouterGenerator(s)))
    for name in ("make_embedder", "make_vector_store", "make_reranker"):
        monkeypatch.setattr(focused, name, lambda s: None)
    FocusedStrategy(Settings(focus_model="a:free, b:free", openrouter_api_keys=(("K", "k"),)))
    assert (seen[0].model, seen[0].options["models"]) == ("a:free", ["a:free", "b:free"])


def test_a_selection_with_broken_json_still_gives_its_numbers():
    reply = '{"needs": [{"info": "pass "k" as 3", "passage": 2}, {"info": "x", "passage": null}, {"info": "y", "passage": 1}]}'
    assert parse_selection(reply, 5) == [1, 0]
