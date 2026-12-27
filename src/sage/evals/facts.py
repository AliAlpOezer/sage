"""Fact-level retrieval scores: did the returned passages state what the answer needs?

A label lists the facts a correct answer must contain, and every judged passage that
states each one. Recall is the share of facts some returned passage states; precision is
the share of returned passages that state at least one. Unlike page labels, this does not
punish a right passage for sitting on another page than the one the labeler had in mind.

Labels live in `evals/facts_v2.jsonl` (LangChain), `facts_sites.jsonl` (the other sites) and
`facts_new.jsonl` (harder ones on all of them), one question per line. Claude wrote them on 2026-12-25 from the indexed passages
(Alp's decision); no model inside sage may read them.
"""

import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FactLabel:
    id: str
    question: str
    category: str
    split: str  # "dev" to tune on, "test" held out
    facts: tuple[str, ...]
    support: Mapping[str, tuple[int, ...]]  # chunk id -> indexes of the facts it states
    judged: frozenset[str]  # every chunk id the labeler looked at


def load_labels(path: str | Path) -> list[FactLabel]:
    labels = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        row = json.loads(line)
        support = {chunk: tuple(facts) for chunk, facts in row["support"].items()}
        stated = {fact for facts in support.values() for fact in facts}
        if stated != set(range(len(row["facts"]))):
            raise ValueError(f"{path}: {row['id']} has facts without a passage, or the reverse")
        labels.append(
            FactLabel(
                id=row["id"],
                question=row["question"],
                category=row["category"],
                split=row["split"],
                facts=tuple(row["facts"]),
                support=support,
                judged=frozenset(row["judged"]) | support.keys(),
            )
        )
    return labels


def fact_scores(returned: Sequence[str], label: FactLabel) -> tuple[float, ...]:
    """(recall, precision, F1, hit) of the returned chunk ids, as in `retrieval.MEASURES`."""
    stating = [label.support[chunk] for chunk in returned if chunk in label.support]
    recall = len({fact for facts in stating for fact in facts}) / len(label.facts)
    precision = len(stating) / max(1, len(returned))
    f1 = 2 * recall * precision / (recall + precision) if stating else 0.0
    return recall, precision, f1, float(bool(stating))


def unjudged(returned: Sequence[str], label: FactLabel) -> list[str]:
    """Returned chunks the labeler never saw; they score as misses until someone looks."""
    return [chunk for chunk in returned if chunk not in label.judged]
