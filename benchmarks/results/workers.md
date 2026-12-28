# LarProg benchmark report

2026-12-28T22:16:22.563403+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 21 · standard inputs

## Baseline comparison · 0 regressions

Threshold 10% and more than three median absolute deviations (MAD). Single build times, zero medians and timings with fewer than three samples are informational.

| Language | Case | Metric | Before | After | Change | Status |
| --- | --- | --- | ---: | ---: | ---: | --- |
| LP | build | build_ms | 750.365 | 539.036 | -28.16% | informational |
| Goose | build | build_ms | 2146.302 | 1414.359 | -34.10% | informational |
| LP | alloc | wall_ms | 92.211 | 45.532 | -50.62% | improvement |
| LP | alloc | cpu_ms | 78.125 | 46.875 | -40.00% | improvement |
| Goose | alloc | wall_ms | 70.200 | 50.140 | -28.58% | improvement |
| Goose | alloc | cpu_ms | 62.500 | 46.875 | -25.00% | noisy |
| LP | threads | wall_ms | 98.718 | 44.291 | -55.13% | improvement |
| LP | threads | cpu_ms | 156.250 | 78.125 | -50.00% | improvement |
| Goose | threads | wall_ms | 94.490 | 65.075 | -31.13% | improvement |
| Goose | threads | cpu_ms | 156.250 | 109.375 | -30.00% | noisy |

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 539.04 | 233472 |
| Goose | 1414.36 | 232960 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | Goose |
| --- | ---: | ---: |
| alloc | 45.532 ± 2.736 | 50.140 ± 2.802 |
| threads | 44.291 ± 2.065 | 65.075 ± 2.268 |

Geometric mean LP / Goose excluding startup · 0.786×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | Goose |
| --- | ---: | ---: |
| alloc | 46.875 ± 0.000 | 46.875 ± 0.000 |
| threads | 78.125 ± 15.625 | 109.375 ± 15.625 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | Goose |
| --- | ---: | ---: |
| alloc | 4.621 ± 0.000 | 4.602 ± 0.000 |
| threads | 4.648 ± 0.000 | 4.613 ± 0.000 |

Geometric mean LP / Goose excluding startup · 1.006×. Lower values favor LP.

Baseline measured 2026-12-28T22:06:46.634419+00:00.
