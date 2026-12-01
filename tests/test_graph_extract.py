import json

import pytest

from sage.graph import extract
from sage.graph.extract import (
    PROMPT_VERSION,
    batches,
    clean,
    entity_key,
    parse_reply,
    read_cache,
    run,
    text_hash,
)
from sage.models import Chunk, Page
from sage.ports import ModelQuotaExhausted

PAGE_A = Page("https://x/a.md", "A", "")
PAGE_B = Page("https://x/b.md", "B", "")


def _chunk(i: int, page: Page = PAGE_A) -> Chunk:
    return Chunk(
        id=f"c{i}", text=f"text {i}", source_url=page.url, title=page.title, position=i
    )


def _reply(count: int, names=("ChatOpenAI", "OpenAI")) -> str:
    excerpt = {
        "entities": [
            {"name": names[0], "type": "class", "description": "A chat model."},
            {"name": names[1], "type": "integration", "description": "A provider."},
        ],
        "relations": [
            {"source": names[0], "target": names[1], "predicate": "integrates with"}
        ],
    }
    body = {"excerpts": [{"excerpt": i, **excerpt} for i in range(1, count + 1)]}
    return f"```json\n{json.dumps(body)}\n```"


class ScriptedModel:
    """Replies from a list: a string is returned, an exception raised."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls: list[str] = []

    def complete(self, system, user):
        self.calls.append(user)
        reply = self.replies.pop(0) if self.replies else _reply(user.count("[Excerpt "))
        if isinstance(reply, Exception):
            raise reply
        return reply


def test_entity_key_ignores_case_backticks_call_parens_and_separators():
    assert (
        entity_key("`create_agent()`") == entity_key("Create-Agent") == "create agent"
    )
    assert entity_key("ChatOpenAI") != entity_key("ChatAnthropic")


def test_clean_keeps_known_types_maps_unknown_to_concept_and_dedupes():
    entities, _ = clean(
        {
            "entities": [
                {"name": "`invoke()`", "type": "Function"},
                {"name": "Invoke", "type": "class"},
                {"name": "streaming", "type": "technique"},
                {"name": "", "type": "class"},
                "junk",
            ]
        }
    )
    assert [(e["name"], e["type"]) for e in entities] == [
        ("invoke", "function"),
        ("streaming", "concept"),
    ]


def test_clean_drops_relations_whose_ends_are_not_entities_of_the_excerpt():
    _, relations = clean(
        {
            "entities": [
                {"name": "A", "type": "class"},
                {"name": "B", "type": "class"},
            ],
            "relations": [
                {"source": "A", "target": "B", "predicate": "Subclass Of"},
                {"source": "A", "target": "Elsewhere", "predicate": "uses"},
                {"source": "A", "target": "a", "predicate": "is"},
                {"source": "B", "target": "A"},
            ],
        }
    )
    assert relations == (
        {"source": "A", "target": "B", "predicate": "subclass_of"},
        {"source": "B", "target": "A", "predicate": "related_to"},
    )


def test_parse_reply_tolerates_fences_and_skips_out_of_range_excerpts():
    found = parse_reply("Sure!\n" + _reply(3), count=2)
    assert sorted(found) == [1, 2]
    with pytest.raises(ValueError, match="no JSON"):
        parse_reply("I cannot help with that.", count=1)
    with pytest.raises(ValueError, match="excerpts"):
        parse_reply('{"entities": []}', count=1)


def test_batches_never_cross_a_page_and_respect_the_size():
    items = [(PAGE_A, _chunk(i)) for i in range(5)] + [(PAGE_B, _chunk(9, PAGE_B))]
    assert [[c.id for c in chunks] for _, chunks in batches(items, 2)] == [
        ["c0", "c1"],
        ["c2", "c3"],
        ["c4"],
        ["c9"],
    ]


def _run(items, model, path, **kwargs):
    return run(
        items,
        model,
        "m",
        path,
        batch_size=2,
        concurrency=1,
        sleep=lambda s: None,
        **kwargs,
    )


def test_a_run_records_every_chunk_with_provenance(tmp_path):
    items = [(PAGE_A, _chunk(i)) for i in range(3)]
    report = _run(items, ScriptedModel([]), tmp_path / "x.jsonl")
    assert (report.total, report.extracted, report.failed, report.stopped) == (
        3,
        3,
        0,
        "",
    )
    cache = read_cache(tmp_path / "x.jsonl")
    record = cache[("c0", text_hash("text 0"), "m", PROMPT_VERSION)]
    assert record.ok and [e["name"] for e in record.entities] == [
        "ChatOpenAI",
        "OpenAI",
    ]


def test_a_quota_stop_keeps_finished_work_and_the_next_run_resumes(tmp_path):
    path = tmp_path / "x.jsonl"
    items = [(PAGE_A, _chunk(i)) for i in range(4)]
    quota = ModelQuotaExhausted("429 on every key")
    first = _run(items, ScriptedModel([_reply(2), quota, quota, quota]), path)
    assert first.extracted == 2 and first.stopped.startswith("quota")

    model = ScriptedModel([])
    second = _run(items, model, path)
    assert (second.cached, second.extracted, second.done) == (2, 2, 4)
    assert len(model.calls) == 1, "only the unfinished batch is sent again"


def test_a_quota_refusal_is_retried_after_a_wait(tmp_path):
    waits = []
    items = [(PAGE_A, _chunk(0))]
    report = run(
        items,
        ScriptedModel([ModelQuotaExhausted("per-minute"), _reply(1)]),
        "m",
        tmp_path / "x.jsonl",
        batch_size=2,
        concurrency=1,
        sleep=waits.append,
    )
    assert report.extracted == 1 and waits == [extract.QUOTA_WAITS[0]]


def test_bad_replies_and_missing_excerpts_are_recorded_failed_and_retried(tmp_path):
    path = tmp_path / "x.jsonl"
    items = [(PAGE_A, _chunk(i)) for i in range(4)]
    first = _run(items, ScriptedModel(["not json", _reply(1)]), path)
    assert (first.extracted, first.failed) == (1, 3)
    second = _run(items, ScriptedModel([]), path)
    assert (second.cached, second.extracted, second.done) == (1, 3, 4)


def test_a_changed_chunk_text_or_prompt_version_is_extracted_again(
    tmp_path, monkeypatch
):
    path = tmp_path / "x.jsonl"
    _run([(PAGE_A, _chunk(0))], ScriptedModel([]), path)
    edited = Chunk(
        id="c0", text="new text", source_url=PAGE_A.url, title="A", position=0
    )
    assert _run([(PAGE_A, edited)], ScriptedModel([]), path).extracted == 1
    monkeypatch.setattr(extract, "PROMPT_VERSION", "entities-v2")
    assert _run([(PAGE_A, edited)], ScriptedModel([]), path).extracted == 1


def test_consecutive_failures_stop_the_run(tmp_path):
    items = [(PAGE_A, _chunk(i)) for i in range(20)]
    report = _run(
        items, ScriptedModel([RuntimeError("down")] * 20), tmp_path / "x.jsonl"
    )
    assert report.stopped.startswith(f"{extract.MAX_CONSECUTIVE_FAILURES} failed calls")
    assert report.failed == 2 * extract.MAX_CONSECUTIVE_FAILURES


def test_a_torn_last_line_is_ignored(tmp_path):
    path = tmp_path / "x.jsonl"
    _run([(PAGE_A, _chunk(0))], ScriptedModel([]), path)
    with path.open("a", encoding="utf-8") as f:
        f.write('{"chunk_id": "c1", "text_sha')
    assert len(read_cache(path)) == 1
