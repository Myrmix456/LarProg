# LarProg benchmark report

2026-12-28T22:43:48.618126+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Rust rustc 1.99.1 (58cf8f9c3 2026-10-13) · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 21 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 512.79 | 233984 |
| Rust | 684.67 | 172032 |
| Goose | 1309.11 | 232960 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | Rust | Goose |
| --- | ---: | ---: | ---: |
| array | 13.563 ± 0.744 | 16.150 ± 1.323 | 14.636 ± 1.008 |
| large | 68.207 ± 2.688 | 92.389 ± 4.146 | 106.172 ± 3.645 |

Geometric mean LP / Goose excluding startup · 0.772×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | Rust | Goose |
| --- | ---: | ---: | ---: |
| array | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| large | 62.500 ± 0.000 | 93.750 ± 15.625 | 93.750 ± 0.000 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | Rust | Goose |
| --- | ---: | ---: | ---: |
| array | 8.137 ± 0.004 | 8.270 ± 0.000 | 8.660 ± 0.000 |
| large | 36.137 ± 0.000 | 36.270 ± 0.004 | 36.660 ± 0.000 |

Geometric mean LP / Goose excluding startup · 0.962×. Lower values favor LP.
