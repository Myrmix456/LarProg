# LarProg benchmark report

2026-12-29T00:22:33.475931+00:00 · Linux-7.0.0-1020-azure-x86_64-with-glibc2.39 · AMD EPYC 9V74 80-Core Processor

LP larc 0.5.0 · Rust rustc 1.100.1 (20ddd0171 2026-11-25) · goose v2026.6 (runtime 7dae532b125a) · Clang Ubuntu clang version 18.1.3 (1ubuntu1) · backend Ubuntu clang version 18.1.3 (1ubuntu1)

Warmups 1 · samples 21 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 164.06 | 32536 |
| LP-base | 164.11 | 28440 |
| Rust | 12994.82 | 4550608 |
| Goose | 546.80 | 42040 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| array | 4.031 ± 0.253 | 3.478 ± 0.082 | 4.466 ± 0.247 | 6.078 ± 0.332 |
| large | 39.258 ± 0.437 | 39.114 ± 0.556 | 52.495 ± 0.847 | 64.022 ± 1.779 |
| map | 3.442 ± 0.236 | 8.691 ± 0.769 | 8.582 ± 0.243 | 9.321 ± 0.758 |
| reduce | 2.658 ± 0.161 | 8.397 ± 0.766 | 7.929 ± 0.118 | 9.883 ± 0.635 |

Geometric mean LP / Goose excluding startup · 0.448×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| array | 3.945 ± 0.263 | 3.412 ± 0.090 | 4.351 ± 0.207 | 5.878 ± 0.312 |
| large | 39.175 ± 0.433 | 39.029 ± 0.551 | 52.392 ± 0.851 | 63.925 ± 1.769 |
| map | 3.277 ± 0.168 | 8.605 ± 0.779 | 8.503 ± 0.258 | 9.247 ± 0.764 |
| reduce | 2.460 ± 0.164 | 8.298 ± 0.736 | 7.854 ± 0.118 | 9.787 ± 0.630 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| array | 5.297 ± 0.000 | 5.293 ± 0.000 | 6.004 ± 0.016 | 6.148 ± 0.023 |
| large | 33.297 ± 0.000 | 33.293 ± 0.000 | 34.004 ± 0.016 | 34.645 ± 0.027 |
| map | 5.297 ± 0.000 | 5.293 ± 0.000 | 6.004 ± 0.027 | 6.160 ± 0.012 |
| reduce | 5.297 ± 0.000 | 5.293 ± 0.000 | 5.996 ± 0.020 | 6.168 ± 0.004 |

Geometric mean LP / Goose excluding startup · 0.884×. Lower values favor LP.

Source [Linux array benchmarks for b74779a](https://github.com/Myrmix456/LarProg/actions/runs/52416266191/job/162140515657). The linux-arrays artifact includes raw JSON while retained by GitHub.
