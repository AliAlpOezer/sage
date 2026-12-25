# Retrieval, dev: facts

## all (n=34)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.718 | 0.524 | 0.584 | 0.882 | reference |
| graph-local | 0.638 | 0.453 | 0.501 | 0.794 | -0.083 [-0.168, -0.004] |
| hybrid-rerank | 0.826 | 0.776 | 0.767 | 0.971 | +0.182 [+0.120, +0.251] |
| hybrid-rerank-v5 | 0.851 | 0.871 | 0.838 | 0.971 | +0.254 [+0.180, +0.333] |
| focused | 0.960 | 0.931 | 0.938 | 1.000 | +0.353 [+0.259, +0.457] |
| focused-free | 0.936 | 0.935 | 0.931 | 1.000 | +0.347 [+0.252, +0.447] |

## aggregate (n=1)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 1.000 | 0.600 | 0.750 | 1.000 | reference |
| graph-local | 1.000 | 0.600 | 0.750 | 1.000 | +0.000 [+0.000, +0.000] |
| hybrid-rerank | 1.000 | 0.800 | 0.889 | 1.000 | +0.139 [+0.139, +0.139] |
| hybrid-rerank-v5 | 1.000 | 0.800 | 0.889 | 1.000 | +0.139 [+0.139, +0.139] |
| focused | 1.000 | 1.000 | 1.000 | 1.000 | +0.250 [+0.250, +0.250] |
| focused-free | 1.000 | 1.000 | 1.000 | 1.000 | +0.250 [+0.250, +0.250] |

## easy (n=17)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.782 | 0.482 | 0.579 | 0.882 | reference |
| graph-local | 0.686 | 0.447 | 0.506 | 0.824 | -0.073 [-0.204, +0.053] |
| hybrid-rerank | 0.869 | 0.765 | 0.780 | 0.941 | +0.201 [+0.091, +0.318] |
| hybrid-rerank-v5 | 0.889 | 0.871 | 0.866 | 0.941 | +0.287 [+0.192, +0.380] |
| focused | 0.989 | 0.939 | 0.956 | 1.000 | +0.377 [+0.240, +0.523] |
| focused-free | 0.984 | 1.000 | 0.991 | 1.000 | +0.412 [+0.279, +0.546] |

## global (n=1)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.833 | 0.600 | 0.698 | 1.000 | reference |
| graph-local | 0.833 | 0.600 | 0.698 | 1.000 | +0.000 [+0.000, +0.000] |
| hybrid-rerank | 0.833 | 1.000 | 0.909 | 1.000 | +0.211 [+0.211, +0.211] |
| hybrid-rerank-v5 | 1.000 | 1.000 | 1.000 | 1.000 | +0.302 [+0.302, +0.302] |
| focused | 1.000 | 1.000 | 1.000 | 1.000 | +0.302 [+0.302, +0.302] |
| focused-free | 1.000 | 1.000 | 1.000 | 1.000 | +0.302 [+0.302, +0.302] |

## hard (n=1)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.333 | 0.200 | 0.250 | 1.000 | reference |
| graph-local | 0.000 | 0.000 | 0.000 | 0.000 | -0.250 [-0.250, -0.250] |
| hybrid-rerank | 0.333 | 0.800 | 0.471 | 1.000 | +0.221 [+0.221, +0.221] |
| hybrid-rerank-v5 | 0.333 | 0.600 | 0.429 | 1.000 | +0.179 [+0.179, +0.179] |
| focused | 0.667 | 0.750 | 0.706 | 1.000 | +0.456 [+0.456, +0.456] |
| focused-free | 0.333 | 0.333 | 0.333 | 1.000 | +0.083 [+0.083, +0.083] |

## multi-hop (n=14)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.638 | 0.586 | 0.595 | 0.857 | reference |
| graph-local | 0.586 | 0.471 | 0.499 | 0.786 | -0.096 [-0.220, +0.015] |
| hybrid-rerank | 0.795 | 0.771 | 0.753 | 1.000 | +0.158 [+0.075, +0.248] |
| hybrid-rerank-v5 | 0.821 | 0.886 | 0.818 | 1.000 | +0.224 [+0.093, +0.371] |
| focused | 0.939 | 0.923 | 0.923 | 1.000 | +0.328 [+0.173, +0.507] |
| focused-free | 0.912 | 0.889 | 0.891 | 1.000 | +0.297 [+0.149, +0.480] |

| variant | passages per question | of them never judged (count as misses) |
|---|---|---|
| baseline | 5.0 | 0 |
| graph-local | 5.0 | 0 |
| hybrid-rerank | 5.0 | 0 |
| hybrid-rerank-v5 | 5.0 | 0 |
| focused | 3.2 | 0 |
| focused-free | 2.8 | 4 |

# Same runs, old page labels

## all (n=22)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.538 | 0.236 | 0.299 | 0.636 | reference |
| graph-local | 0.629 | 0.209 | 0.305 | 0.682 | +0.006 [-0.096, +0.095] |
| hybrid-rerank | 0.742 | 0.373 | 0.470 | 0.818 | +0.171 [+0.076, +0.270] |
| hybrid-rerank-v5 | 0.583 | 0.309 | 0.372 | 0.682 | +0.073 [-0.038, +0.191] |
| focused | 0.606 | 0.548 | 0.551 | 0.682 | +0.252 [+0.095, +0.409] |
| focused-free | 0.545 | 0.451 | 0.475 | 0.591 | +0.176 [+0.010, +0.345] |

## v1 (n=22)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.538 | 0.236 | 0.299 | 0.636 | reference |
| graph-local | 0.629 | 0.209 | 0.305 | 0.682 | +0.006 [-0.096, +0.095] |
| hybrid-rerank | 0.742 | 0.373 | 0.470 | 0.818 | +0.171 [+0.076, +0.270] |
| hybrid-rerank-v5 | 0.583 | 0.309 | 0.372 | 0.682 | +0.073 [-0.038, +0.191] |
| focused | 0.606 | 0.548 | 0.551 | 0.682 | +0.252 [+0.095, +0.409] |
| focused-free | 0.545 | 0.451 | 0.475 | 0.591 | +0.176 [+0.010, +0.345] |

Collection `langchain-2026-11-16`, 2026-12-25.
