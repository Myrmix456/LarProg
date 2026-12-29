# LarProg benchmark report

2026-12-29T00:38:06.014936+00:00 · Linux-7.0.0-1020-azure-x86_64-with-glibc2.39 · AMD EPYC 9V74 80-Core Processor

LP larc 0.5.0 · Rust rustc 1.100.1 (20ddd0171 2026-11-25) · goose v2026.6 (runtime 7dae532b125a) · Clang Ubuntu clang version 18.1.3 (1ubuntu1) · backend Ubuntu clang version 18.1.3 (1ubuntu1)

Warmups 1 · samples 40 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 164.06 | 32536 |
| LP-base | 164.12 | 28440 |
| Rust | 12795.40 | 4550608 |
| Goose | 346.42 | 42040 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| array | 3.424 ± 0.167 | 3.388 ± 0.162 | 4.932 ± 0.592 | 5.795 ± 0.327 |
| large | 40.160 ± 0.566 | 39.901 ± 0.427 | 52.881 ± 0.547 | 63.374 ± 0.578 |
| map | 3.198 ± 0.071 | 7.908 ± 0.126 | 9.884 ± 0.569 | 9.311 ± 0.635 |
| reduce | 2.465 ± 0.048 | 7.838 ± 0.136 | 9.157 ± 0.545 | 10.003 ± 0.564 |

Geometric mean LP / Goose excluding startup · 0.422×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| array | 3.350 ± 0.165 | 3.320 ± 0.150 | 4.852 ± 0.589 | 5.537 ± 0.309 |
| large | 40.072 ± 0.562 | 39.820 ± 0.431 | 52.779 ± 0.541 | 63.273 ± 0.576 |
| map | 3.133 ± 0.069 | 7.835 ± 0.129 | 9.716 ± 0.598 | 9.174 ± 0.617 |
| reduce | 2.396 ± 0.047 | 7.769 ± 0.133 | 9.072 ± 0.557 | 9.918 ± 0.590 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | LP-base | Rust | Goose |
| --- | ---: | ---: | ---: | ---: |
| array | 5.297 ± 0.000 | 5.293 ± 0.000 | 6.008 ± 0.004 | 6.160 ± 0.012 |
| large | 33.297 ± 0.000 | 33.293 ± 0.000 | 34.008 ± 0.000 | 34.641 ± 0.025 |
| map | 5.297 ± 0.000 | 5.293 ± 0.000 | 6.008 ± 0.000 | 6.154 ± 0.018 |
| reduce | 5.297 ± 0.000 | 5.293 ± 0.000 | 6.008 ± 0.006 | 6.156 ± 0.016 |

Geometric mean LP / Goose excluding startup · 0.884×. Lower values favor LP.

Source [Linux x86-64 on 8df59fb](https://github.com/Myrmix456/LarProg/actions/runs/52418446071/job/162147952527). The linux-arrays artifact includes raw JSON while retained by GitHub.
