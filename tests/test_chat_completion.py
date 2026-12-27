import json

import httpx
import pytest

from sage.adapters.chat_generator import _ChatGenerator
from sage.ports import EmptyCompletion


class CannedGenerator(_ChatGenerator):
    url, model, max_tokens, system = "https://x", "m", 10, ""

    def __init__(self, content: str | None):
        body = {"choices": [{"message": {"content": content}, "finish_reason": "length"}]}
        self.options = {"temperature": 0.0}
        self.sent: list[dict] = []

        def answer(request: httpx.Request) -> httpx.Response:
            self.sent.append(json.loads(request.content))
            return httpx.Response(200, json=body)

        self.transport = httpx.MockTransport(answer)

    def _client(self) -> httpx.Client:
        return httpx.Client(transport=self.transport)


def test_the_text_is_returned():
    assert CannedGenerator(" hi ").complete("s", "u") == "hi"


def test_options_travel_with_the_request():
    model = CannedGenerator("hi")
    model.complete("s", "u")
    assert model.sent[0]["temperature"] == 0.0


@pytest.mark.parametrize("content", ["", None])
def test_a_reply_without_text_says_so(content):
    with pytest.raises(EmptyCompletion, match="length"):
        CannedGenerator(content).complete("s", "u")
