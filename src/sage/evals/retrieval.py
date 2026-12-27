"""Retrieval precision, recall and F1 with intervals, and the older page-level score.

Page scores, per answerable question over the chunks a strategy returns: recall is the share
of labeled pages reached, precision the share of chunks that come from a labeled page, F1
their harmonic mean. They are a lower bound, because an unlabeled page can hold the answer
too; `sage.evals.facts` scores the passages themselves.
Differences are paired per question and reported with a bootstrap interval, because a
handful of questions moves a mean far more than most changes do.
"""

from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

MEASURES = ("recall", "precision", "F1", "hit")
_RESAMPLES = 5000


@dataclass(frozen=True)
class Interval:
    mean: float
    low: float
    high: float


def page_scores(retrieved_urls: Sequence[str], gold_urls: Sequence[str]) -> tuple[float, ...]:
    """(recall, precision, F1, hit) of one question; one value per name in `MEASURES`."""
    gold = set(gold_urls)
    recall = len(gold & set(retrieved_urls)) / len(gold)
    precision = sum(url in gold for url in retrieved_urls) / max(1, len(retrieved_urls))
    f1 = 2 * recall * precision / (recall + precision) if recall else 0.0
    return recall, precision, f1, float(recall > 0)


def bootstrap(values: Sequence[float]) -> Interval:
    """Mean with a 95% bootstrap interval; seeded, so a report is reproducible."""
    data = np.asarray(values, dtype=float)
    picks = np.random.default_rng(0).integers(0, len(data), (_RESAMPLES, len(data)))
    low, high = np.percentile(data[picks].mean(axis=1), [2.5, 97.5])
    return Interval(float(data.mean()), float(low), float(high))


def report(
    scores: dict[str, dict[str, tuple[float, ...]]], categories: dict[str, str], title: str
) -> str:
    """Markdown table over `scores[variant][question id]`; the first variant is the reference."""
    reference = next(iter(scores))
    groups = {"all": list(categories)}
    for name in sorted(set(categories.values())):
        groups[name] = [i for i, category in categories.items() if category == name]

    lines = [f"# {title}", ""]
    for group, ids in groups.items():
        lines += [
            f"## {group} (n={len(ids)})",
            "",
            f"| variant | {' | '.join(MEASURES)} | F1 vs {reference} (95% interval) |",
            "|---|" + "---|" * (len(MEASURES) + 1),
        ]
        for variant, by_id in scores.items():
            means = np.mean([by_id[i] for i in ids], axis=0)
            if variant == reference:
                change = "reference"
            else:
                f1 = MEASURES.index("F1")
                delta = bootstrap([by_id[i][f1] - scores[reference][i][f1] for i in ids])
                change = f"{delta.mean:+.3f} [{delta.low:+.3f}, {delta.high:+.3f}]"
            cells = " | ".join(f"{mean:.3f}" for mean in means)
            lines.append(f"| {variant} | {cells} | {change} |")
        lines.append("")
    return "\n".join(lines)
