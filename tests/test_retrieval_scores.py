import pytest

from sage.evals.retrieval import bootstrap, page_scores, report


def test_page_scores():
    recall, precision, f1, hit = page_scores(["a", "a", "x", "y"], ["a", "b"])
    assert (recall, precision, hit) == (0.5, 0.5, 1.0)
    assert f1 == pytest.approx(0.5)


def test_a_miss_scores_zero_everywhere():
    assert page_scores(["x"], ["a"]) == (0.0, 0.0, 0.0, 0.0)
    assert page_scores([], ["a"]) == (0.0, 0.0, 0.0, 0.0)


def test_bootstrap_brackets_the_mean_and_repeats():
    interval = bootstrap([0.0, 1.0, 1.0, 0.0, 1.0])
    assert interval.low < interval.mean == 0.6 < interval.high
    assert bootstrap([0.0, 1.0, 1.0, 0.0, 1.0]) == interval


def test_report_compares_with_the_first_variant_per_category():
    scores = {
        "baseline": {"e1": page_scores(["x"], ["a"]), "m1": page_scores(["x"], ["a"])},
        "better": {"e1": page_scores(["a"], ["a"]), "m1": page_scores(["x"], ["a"])},
    }
    text = report(scores, {"e1": "easy", "m1": "multi-hop"}, "Title")
    easy = text.split("## easy")[1].split("##")[0]
    multi_hop = text.split("## multi-hop")[1]
    assert "+1.000 [+1.000, +1.000]" in easy
    assert "+0.000 [+0.000, +0.000]" in multi_hop
