# LarProg benchmark report

2026-12-29T00:38:29.785896+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Rust rustc 1.99.1 (58cf8f9c3 2026-10-13) · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 40 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 2582.72 | 236032 |
| LP-base | 371.46 | 234496 |
| Rust | 511.46 | 174080 |
| Goose | 996.66 | 235008 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| array | 7.436 ± 0.440 | 7.630 ± 0.756 | 8.859 ± 0.638 | 8.048 ± 0.627 |
| large | 40.519 ± 1.010 | 40.669 ± 0.879 | 56.965 ± 1.083 | 65.169 ± 1.045 |
| map | 5.744 ± 0.718 | 11.352 ± 0.565 | 11.716 ± 0.519 | 10.819 ± 0.594 |
| reduce | 5.542 ± 0.476 | 11.827 ± 0.637 | 11.990 ± 0.765 | 10.263 ± 0.448 |

Geometric mean LP / Goose excluding startup · 0.637×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| array | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 |
| large | 46.875 ± 0.000 | 31.250 ± 0.000 | 62.500 ± 0.000 | 62.500 ± 0.000 |
| map | 0.000 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| reduce | 0.000 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 0.000 ± 0.000 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| array | 8.145 ± 0.000 | 8.137 ± 0.000 | 8.262 ± 0.004 | 8.656 ± 0.002 |
| large | 36.145 ± 0.000 | 36.137 ± 0.000 | 36.262 ± 0.004 | 36.656 ± 0.004 |
| map | 8.145 ± 0.000 | 8.137 ± 0.000 | 8.266 ± 0.004 | 8.656 ± 0.004 |
| reduce | 8.145 ± 0.000 | 8.137 ± 0.000 | 8.266 ± 0.008 | 8.652 ± 0.004 |

Geometric mean LP / Goose excluding startup · 0.952×. Lower values favor LP.
