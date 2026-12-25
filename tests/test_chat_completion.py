import httpx
import pytest

from sage.adapters.chat_generator import _ChatGenerator
from sage.ports import EmptyCompletion


class CannedGenerator(_ChatGenerator):
    url, model, max_tokens, system = "https://x", "m", 10, ""

    def __init__(self, content: str | None):
        body = {"choices": [{"message": {"content": content}, "finish_reason": "length"}]}
        self.transport = httpx.MockTransport(lambda request: httpx.Response(200, json=body))

    def _client(self) -> httpx.Client:
        return httpx.Client(transport=self.transport)


def test_the_text_is_returned():
    assert CannedGenerator(" hi ").complete("s", "u") == "hi"


@pytest.mark.parametrize("content", ["", None])
def test_a_reply_without_text_says_so(content):
    with pytest.raises(EmptyCompletion, match="length"):
        CannedGenerator(content).complete("s", "u")
