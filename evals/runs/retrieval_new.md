# Retrieval, new: facts

## all (n=36)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.729 | 0.400 | 0.499 | 0.861 | reference |
| hybrid | 0.805 | 0.461 | 0.561 | 0.917 | +0.062 [-0.009, +0.132] |
| focused-open | 0.956 | 0.922 | 0.930 | 1.000 | +0.431 [+0.330, +0.536] |

## aggregate (n=12)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.790 | 0.333 | 0.449 | 0.917 | reference |
| hybrid | 0.790 | 0.317 | 0.433 | 0.917 | -0.017 [-0.121, +0.088] |
| focused-open | 0.950 | 0.882 | 0.897 | 1.000 | +0.448 [+0.265, +0.620] |

## global (n=6)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.656 | 0.533 | 0.574 | 0.833 | reference |
| hybrid | 0.750 | 0.667 | 0.691 | 1.000 | +0.117 [-0.122, +0.339] |
| focused-open | 0.889 | 0.868 | 0.875 | 1.000 | +0.301 [+0.145, +0.556] |

## multi-hop (n=18)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.713 | 0.400 | 0.507 | 0.833 | reference |
| hybrid | 0.833 | 0.489 | 0.603 | 0.889 | +0.096 [+0.007, +0.189] |
| focused-open | 0.981 | 0.968 | 0.970 | 1.000 | +0.463 [+0.321, +0.608] |

| variant | passages per question | of them never judged (count as misses) |
|---|---|---|
| baseline | 5.0 | 0 |
| hybrid | 5.0 | 0 |
| focused-open | 2.6 | 2 |

Collection `tech-docs-hybrid`, 2026-12-25.
