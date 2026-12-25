import json

import pytest

from sage.evals.facts import FactLabel, fact_scores, load_labels, unjudged

LABEL = FactLabel(
    id="q",
    question="?",
    category="multi-hop",
    split="dev",
    facts=("a", "b"),
    support={"c1": (0,), "c2": (0,), "c3": (0, 1)},
    judged=frozenset({"c1", "c2", "c3", "c4"}),
)


def test_two_passages_with_the_same_fact_are_precise_but_cover_half():
    recall, precision, f1, hit = fact_scores(["c1", "c2"], LABEL)
    assert (recall, precision, hit) == (0.5, 1.0, 1.0)
    assert f1 == pytest.approx(2 / 3)


def test_one_passage_with_every_fact_is_perfect():
    assert fact_scores(["c3"], LABEL) == (1.0, 1.0, 1.0, 1.0)


def test_irrelevant_passages_only_cost_precision():
    assert fact_scores(["c3", "c4"], LABEL)[:2] == (1.0, 0.5)


@pytest.mark.parametrize("returned", [[], ["c4"]])
def test_nothing_useful_scores_zero(returned):
    assert fact_scores(returned, LABEL) == (0.0, 0.0, 0.0, 0.0)


def test_unjudged_chunks_are_reported():
    assert unjudged(["c1", "c4", "new"], LABEL) == ["new"]


def test_a_fact_without_a_passage_is_a_broken_label(tmp_path):
    row = {
        "id": "q", "question": "?", "category": "easy", "split": "dev",
        "facts": ["a", "b"], "support": {"c1": [0]}, "judged": ["c1"],
    }
    path = tmp_path / "facts.jsonl"
    path.write_text(json.dumps(row))
    with pytest.raises(ValueError, match="q has facts without a passage"):
        load_labels(path)
