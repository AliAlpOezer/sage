# Retrieval, test: facts

## all (n=30)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.637 | 0.507 | 0.538 | 0.867 | reference |
| hybrid-rerank | 0.801 | 0.660 | 0.686 | 0.967 | +0.148 [+0.069, +0.229] |
| hybrid-rerank-v5 | 0.797 | 0.727 | 0.732 | 0.967 | +0.194 [+0.120, +0.268] |
| focused | 0.904 | 0.946 | 0.898 | 1.000 | +0.360 [+0.241, +0.477] |

## aggregate (n=3)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.572 | 0.467 | 0.496 | 1.000 | reference |
| hybrid-rerank | 0.686 | 0.800 | 0.728 | 1.000 | +0.232 [+0.125, +0.321] |
| hybrid-rerank-v5 | 0.712 | 0.800 | 0.734 | 1.000 | +0.239 [+0.078, +0.388] |
| focused | 0.712 | 1.000 | 0.747 | 1.000 | +0.251 [+0.115, +0.388] |

## global (n=4)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.525 | 0.450 | 0.451 | 0.750 | reference |
| hybrid-rerank | 0.625 | 0.550 | 0.538 | 1.000 | +0.087 [-0.142, +0.316] |
| hybrid-rerank-v5 | 0.492 | 0.700 | 0.566 | 1.000 | +0.115 [-0.121, +0.375] |
| focused | 0.742 | 1.000 | 0.824 | 1.000 | +0.373 [-0.002, +0.749] |

## multi-hop (n=23)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.665 | 0.522 | 0.559 | 0.870 | reference |
| hybrid-rerank | 0.846 | 0.661 | 0.706 | 0.957 | +0.147 [+0.057, +0.244] |
| hybrid-rerank-v5 | 0.861 | 0.722 | 0.760 | 0.957 | +0.201 [+0.124, +0.285] |
| focused | 0.957 | 0.930 | 0.930 | 1.000 | +0.371 [+0.247, +0.503] |

| variant | passages per question | of them never judged (count as misses) |
|---|---|---|
| baseline | 5.0 | 0 |
| hybrid-rerank | 5.0 | 0 |
| hybrid-rerank-v5 | 5.0 | 0 |
| focused | 2.9 | 0 |

Snapshot `langchain-2026-11-16`, 2026-12-25.
