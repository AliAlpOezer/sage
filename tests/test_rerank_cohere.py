import httpx
import pytest

from sage.adapters import rerank
from sage.config import Settings
from sage.models import Chunk, ScoredChunk
from sage.ports import ModelQuotaExhausted

HITS = [ScoredChunk(Chunk(str(i), f"text {i}", "u", "T", i), 0.5) for i in range(2)]


@pytest.fixture
def cohere(monkeypatch):
    """Answer each call with the next status code; records the seconds waited."""
    waits: list[float] = []
    monkeypatch.setattr(rerank.time, "sleep", waits.append)

    def answer_with(*codes: int) -> tuple[rerank.CohereReranker, list[float]]:
        remaining = iter(codes)
        body = {"results": [{"index": 1, "relevance_score": 0.9}, {"index": 0, "relevance_score": 0.1}]}
        transport = httpx.MockTransport(lambda request: httpx.Response(next(remaining), json=body))
        client = httpx.Client
        monkeypatch.setattr(rerank.httpx, "Client", lambda **kw: client(transport=transport, **kw))
        return rerank.CohereReranker(Settings(cohere_api_key="k")), waits

    return answer_with


def test_orders_by_relevance(cohere):
    reranker, _ = cohere(200)
    assert [hit.chunk.id for hit in reranker.rerank("q", HITS)] == ["1", "0"]


def test_waits_out_a_rate_limit(cohere):
    reranker, waits = cohere(429, 429, 200)
    assert len(reranker.rerank("q", HITS)) == 2
    assert waits == [2, 4]


def test_a_limit_that_never_clears_raises(cohere):
    reranker, waits = cohere(*[429] * 6)
    with pytest.raises(httpx.HTTPStatusError):
        reranker.rerank("q", HITS)
    assert sum(waits) > 60


def test_a_used_up_month_is_not_waited_out(monkeypatch):
    spent = httpx.MockTransport(lambda r: httpx.Response(429, text="limited to 1000 API calls / month"))
    client = httpx.Client
    monkeypatch.setattr(rerank.httpx, "Client", lambda **kw: client(transport=spent, **kw))
    monkeypatch.setattr(rerank.time, "sleep", lambda s: pytest.fail("waited"))
    with pytest.raises(ModelQuotaExhausted):
        rerank.CohereReranker(Settings(cohere_api_key="k")).rerank("q", HITS)


def test_a_client_error_is_not_retried(cohere):
    reranker, waits = cohere(400)
    with pytest.raises(httpx.HTTPStatusError):
        reranker.rerank("q", HITS)
    assert waits == []
