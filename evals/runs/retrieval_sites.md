# Retrieval, sites: facts

## all (n=48)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.624 | 0.296 | 0.376 | 0.771 | reference |
| hybrid-rerank | 0.885 | 0.538 | 0.625 | 0.958 | +0.249 [+0.169, +0.327] |
| focused-free | 0.977 | 0.932 | 0.947 | 1.000 | +0.571 [+0.494, +0.647] |

## aggregate (n=4)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.750 | 0.350 | 0.448 | 0.750 | reference |
| hybrid-rerank | 1.000 | 0.500 | 0.604 | 1.000 | +0.156 [+0.045, +0.278] |
| focused-free | 1.000 | 0.875 | 0.917 | 1.000 | +0.468 [+0.190, +0.833] |

## easy (n=28)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.649 | 0.271 | 0.363 | 0.714 | reference |
| hybrid-rerank | 0.881 | 0.457 | 0.568 | 0.929 | +0.205 [+0.102, +0.315] |
| focused-free | 0.970 | 0.902 | 0.927 | 1.000 | +0.564 [+0.460, +0.671] |

## multi-hop (n=16)

| variant | recall | precision | F1 | hit | F1 vs baseline (95% interval) |
|---|---|---|---|---|---|
| baseline | 0.549 | 0.325 | 0.381 | 0.875 | reference |
| hybrid-rerank | 0.865 | 0.688 | 0.730 | 1.000 | +0.349 [+0.230, +0.481] |
| focused-free | 0.984 | 1.000 | 0.991 | 1.000 | +0.610 [+0.499, +0.721] |

| variant | passages per question | of them never judged (count as misses) |
|---|---|---|
| baseline | 5.0 | 0 |
| hybrid-rerank | 5.0 | 0 |
| focused-free | 1.9 | 7 |

Collection `tech-docs-hybrid`, 2026-12-25.
