"""Ranking what a one-hop graph expansion reached (graph.md G20).

Shared by `graph-local` and `graph-entity`, so the two differ only in which edges they
walk: a score gap between them is the graph's, not the ranking's.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping

from sage.adapters.rrf import fuse

# Best-supported non-seed candidates that join the seeds in the final ranking.
POOL = 50


def support(
    seeds: Mapping[str, float], edges: Iterable[tuple[str, str, float]]
) -> dict[str, float]:
    """Sum over seeds of (seed similarity x weight) for each `(seed, candidate, weight)` edge.

    `edges` holds one row per (seed, candidate) pair, already reduced to its strongest
    edge, so a candidate gains once per seed that reaches it, not once per path.
    """
    total: dict[str, float] = defaultdict(float)
    for seed, candidate, weight in edges:
        if candidate != seed:
            total[candidate] += seeds[seed] * weight
    return dict(total)


def rank(
    seeds: Mapping[str, float],
    edges: Iterable[Mapping[str, object]],
    k: int,
    pool: int = POOL,
) -> list[tuple[str, float]]:
    """RRF of the seeds plus the `pool` best-supported candidates, by similarity and by support.

    `seeds`: id -> similarity to the question. `edges`: rows with `seed`, `candidate`,
    `weight` (the strongest edge between the two) and `similarity` (the candidate's).
    Ranks, not raw scores, so a cosine and a support sum need no calibration.
    """
    rows = list(edges)
    supported = support(seeds, ((r["seed"], r["candidate"], r["weight"]) for r in rows))  # type: ignore[misc]
    similarity: dict[str, float] = {
        **{r["candidate"]: r["similarity"] for r in rows},
        **seeds,
    }  # type: ignore[misc]

    def by(signal: Mapping[str, float]):
        return lambda c: (-signal.get(c, 0.0), -similarity[c], c)

    reached = sorted((c for c in supported if c not in seeds), key=by(supported))
    candidates = [*seeds, *reached[:pool]]
    by_similarity = sorted(candidates, key=by(similarity))
    by_support = sorted(
        (c for c in candidates if supported.get(c, 0.0) > 0), key=by(supported)
    )
    return fuse([by_similarity, by_support])[:k]
