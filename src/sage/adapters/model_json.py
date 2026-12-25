"""Reading the JSON object out of a chat model's reply."""

import json
from collections.abc import Mapping
from typing import Any


def first_object(reply: str) -> Mapping[str, Any]:
    """The first JSON object in `reply`; models add prose, or a second object, around it."""
    try:
        body, _ = json.JSONDecoder().raw_decode(reply[max(0, reply.find("{")) :])
    except json.JSONDecodeError as exc:
        raise ValueError(f"the reply is not valid JSON: {exc.msg}") from None
    if not isinstance(body, Mapping):
        raise ValueError("the reply holds no JSON object")  # noqa: TRY004 - a bad reply, not a bad call
    return body
