"""The eval harness links each answer to its trace and puts the judge's scores on it."""

import json
from types import SimpleNamespace

import pandas as pd

from sage import factory
from sage.config import Settings
from sage.evals import harness
from sage.evals.dataset import Triple
from sage.evals.scorecard import METRIC_COLS
from sage.service import Answer, Source


class RecordingTracer:
    def __init__(self, settings: Settings):
        self.scores: list[tuple[str, str, float]] = []

    def score(self, trace_id, name, value, comment=None):
        self.scores.append((trace_id, name, value))

    def flush(self):
        pass


_TRACER = RecordingTracer(Settings())
factory.register_tracer("recording-test")(lambda settings: _TRACER)

_TRIPLES = [
    Triple(id="q1", question="how?", ground_truth="so", source_urls=["https://x/1.md"]),
    Triple(id="q2", question="what?", ground_truth="none", category=harness.UNANSWERABLE),
]


def test_answers_carry_their_trace_and_scores_land_on_it(tmp_path, monkeypatch):
    settings = Settings(tracer="recording-test", generator="openrouter", generation_model="m")
    monkeypatch.setattr(harness, "load_triples", lambda path: _TRIPLES)
    monkeypatch.setattr(harness, "_run_dir", lambda name: tmp_path)
    monkeypatch.setattr(harness, "_write_run", lambda *a, **k: None)

    calls = []

    def fake_answer(question, settings, session_id, tags):
        calls.append((session_id, tags))
        source = Source(n=1, title="t", url="https://x/1.md", score=1.0, text="ctx")
        return Answer(answer="a", sources=[source], strategy="vector", trace_id=f"trace-{question}")

    monkeypatch.setattr(harness, "pipeline_answer", fake_answer)
    harness.phase_generate("hybrid", settings)

    records = [json.loads(line) for line in (tmp_path / "answers.jsonl").read_text().splitlines()]
    assert [r["trace_id"] for r in records] == ["trace-how?", "trace-what?"]
    assert calls[0] == ("eval:hybrid", ("eval", "variant:hybrid", "triple:q1"))

    metrics = dict.fromkeys(METRIC_COLS, 0.5)
    monkeypatch.setattr(harness, "build_judge", lambda s: (SimpleNamespace(langchain_llm=None), None))
    monkeypatch.setattr(harness, "judge_abstention", lambda llm, q, a: 1.0)
    monkeypatch.setattr(harness, "default_metrics", list)
    monkeypatch.setattr(harness, "default_run_config", lambda s: None)
    monkeypatch.setattr(
        harness,
        "evaluate",
        lambda dataset, **k: SimpleNamespace(to_pandas=lambda: pd.DataFrame([metrics] * len(dataset))),
    )
    harness.phase_score("hybrid", settings)

    assert sorted(_TRACER.scores) == sorted(
        [("trace-how?", col, 0.5) for col in METRIC_COLS]
        + [("trace-how?", harness.SOURCE_HIT, 1.0), ("trace-what?", harness.ABSTAINED, 1.0)]
    )
