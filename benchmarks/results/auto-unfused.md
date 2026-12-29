# LarProg benchmark report

2026-12-29T00:13:45.592680+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Rust rustc 1.99.1 (58cf8f9c3 2026-10-13) · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 21 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 720.40 | 236032 |
| LP-base | 668.98 | 234496 |
| Rust | 934.21 | 174080 |
| Goose | 1787.46 | 235008 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| map | 30.141 ± 2.214 | 29.286 ± 2.075 | 29.889 ± 2.369 | 27.919 ± 2.483 |
| reduce | 23.124 ± 1.037 | 26.080 ± 1.642 | 26.960 ± 1.958 | 23.512 ± 1.112 |

Geometric mean LP / Goose excluding startup · 1.030×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| map | 15.625 ± 0.000 | 31.250 ± 0.000 | 31.250 ± 0.000 | 15.625 ± 0.000 |
| reduce | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 15.625 | 15.625 ± 0.000 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| map | 8.145 ± 0.004 | 8.141 ± 0.000 | 8.266 ± 0.004 | 8.656 ± 0.004 |
| reduce | 8.145 ± 0.004 | 8.141 ± 0.000 | 8.266 ± 0.004 | 8.656 ± 0.000 |

Geometric mean LP / Goose excluding startup · 0.941×. Lower values favor LP.
