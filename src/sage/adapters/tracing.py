"""Tracer adapters: where the record of each question goes.

- `none`: records nothing. The default when no Langfuse keys are set.
- `langfuse`: Langfuse over OpenTelemetry. The SDK reads LANGFUSE_PUBLIC_KEY,
  LANGFUSE_SECRET_KEY and LANGFUSE_BASE_URL itself, exports in the background, and
  flushes at interpreter exit. It is imported on first use, so the other adapters
  never pay its import cost.
"""

from collections.abc import Iterable, Iterator, Mapping
from contextlib import AbstractContextManager, contextmanager, nullcontext
from typing import Any

from sage.config import Settings
from sage.factory import register_tracer
from sage.ports import Observation, ObservationKind


class _Unrecorded:
    def update(self, **fields: Any) -> None:
        pass


_UNRECORDED = _Unrecorded()


@register_tracer("none")
class NoopTracer:
    def __init__(self, settings: Settings):
        pass

    def trace(self, name: str, **_: Any) -> AbstractContextManager[Observation]:
        return nullcontext(_UNRECORDED)

    def observe(self, name: str, **_: Any) -> AbstractContextManager[Observation]:
        return nullcontext(_UNRECORDED)

    def current_trace_id(self) -> str | None:
        return None

    def score(self, trace_id: str, name: str, value: float, comment: str | None = None) -> None:
        pass

    def flush(self) -> None:
        pass


@contextmanager
def _marking_errors(observation_cm: AbstractContextManager[Any]) -> Iterator[Observation]:
    with observation_cm as observation:
        try:
            yield observation
        except BaseException as e:
            observation.update(level="ERROR", status_message=f"{type(e).__name__}: {e}"[:1000])
            raise


@register_tracer("langfuse")
class LangfuseTracer:
    def __init__(self, settings: Settings, client: Any = None):
        from langfuse import get_client, propagate_attributes

        self._client = client or get_client()
        self._propagate = propagate_attributes

    @contextmanager
    def trace(
        self,
        name: str,
        *,
        input: Any = None,
        session_id: str | None = None,
        tags: Iterable[str] = (),
        metadata: Mapping[str, str] | None = None,
    ) -> Iterator[Observation]:
        root = self._client.start_as_current_observation(name=name, input=input)
        with _marking_errors(root) as observation, self._propagate(
            trace_name=name,
            session_id=session_id,
            tags=list(tags) or None,
            metadata=dict(metadata) if metadata else None,
        ):
            yield observation

    def observe(
        self, name: str, *, kind: ObservationKind = "span", **fields: Any
    ) -> AbstractContextManager[Observation]:
        if self.current_trace_id() is None:
            return nullcontext(_UNRECORDED)
        return _marking_errors(
            self._client.start_as_current_observation(name=name, as_type=kind, **fields)
        )

    def current_trace_id(self) -> str | None:
        return self._client.get_current_trace_id()

    def score(self, trace_id: str, name: str, value: float, comment: str | None = None) -> None:
        self._client.create_score(trace_id=trace_id, name=name, value=value, comment=comment)

    def flush(self) -> None:
        self._client.flush()
