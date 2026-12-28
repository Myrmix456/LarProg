# LarProg benchmark report

2026-12-28T22:42:10.660895+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Rust rustc 1.99.1 (58cf8f9c3 2026-10-13) · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 21 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 530.14 | 233984 |
| Rust | 729.79 | 172032 |
| Goose | 1394.69 | 232960 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | Rust | Goose |
| --- | ---: | ---: | ---: |
| array | 15.931 ± 1.142 | 16.365 ± 1.140 | 14.992 ± 1.023 |
| large | 91.794 ± 1.606 | 93.889 ± 3.220 | 105.693 ± 3.481 |

Geometric mean LP / Goose excluding startup · 0.961×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | Rust | Goose |
| --- | ---: | ---: | ---: |
| array | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| large | 93.750 ± 15.625 | 93.750 ± 0.000 | 93.750 ± 0.000 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | Rust | Goose |
| --- | ---: | ---: | ---: |
| array | 8.141 ± 0.000 | 8.270 ± 0.004 | 8.660 ± 0.000 |
| large | 36.141 ± 0.000 | 36.270 ± 0.004 | 36.660 ± 0.000 |

Geometric mean LP / Goose excluding startup · 0.963×. Lower values favor LP.
