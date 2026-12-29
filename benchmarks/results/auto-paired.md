# LarProg benchmark report

2026-12-29T00:21:55.240629+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Rust rustc 1.99.1 (58cf8f9c3 2026-10-13) · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 21 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 654.40 | 236032 |
| LP-base | 667.00 | 234496 |
| Rust | 809.36 | 174080 |
| Goose | 1479.22 | 235008 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| map | 16.773 ± 1.570 | 27.037 ± 3.604 | 26.325 ± 3.483 | 24.485 ± 2.744 |
| reduce | 17.010 ± 1.551 | 30.073 ± 3.502 | 29.919 ± 3.500 | 25.619 ± 3.613 |

Geometric mean LP / Goose excluding startup · 0.674×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| map | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| reduce | 0.000 ± 0.000 | 31.250 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| map | 8.145 ± 0.000 | 8.137 ± 0.004 | 8.266 ± 0.004 | 8.652 ± 0.004 |
| reduce | 8.145 ± 0.000 | 8.137 ± 0.000 | 8.266 ± 0.004 | 8.652 ± 0.004 |

Geometric mean LP / Goose excluding startup · 0.941×. Lower values favor LP.
