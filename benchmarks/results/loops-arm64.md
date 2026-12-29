# LarProg benchmark report

2026-12-29T00:38:31.655301+00:00 · Linux-7.0.0-1020-azure-aarch64-with-glibc2.39 · aarch64

LP larc 0.5.0 · Rust rustc 1.100.1 (20ddd0171 2026-11-25) · backend Ubuntu clang version 18.1.3 (1ubuntu1)

Warmups 1 · samples 30 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 164.10 | 75544 |
| LP-base | 164.06 | 75544 |
| Rust | 6835.04 | 4665512 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | LP-base | Rust |
| --- | ---: | ---: | ---: |
| array | 3.726 ± 0.097 | 3.758 ± 0.130 | 4.996 ± 0.225 |
| large | 40.232 ± 2.872 | 40.978 ± 2.838 | 39.392 ± 0.850 |
| map | 4.585 ± 0.171 | 13.249 ± 0.247 | 13.591 ± 0.222 |
| reduce | 2.624 ± 0.087 | 15.776 ± 0.124 | 16.054 ± 0.115 |

## Process CPU time (ms)

Median ± MAD

| Case | LP | LP-base | Rust |
| --- | ---: | ---: | ---: |
| array | 3.638 ± 0.092 | 3.663 ± 0.136 | 4.899 ± 0.218 |
| large | 40.122 ± 2.860 | 40.876 ± 2.859 | 39.280 ± 0.853 |
| map | 4.485 ± 0.171 | 13.157 ± 0.246 | 13.486 ± 0.211 |
| reduce | 2.527 ± 0.087 | 15.689 ± 0.128 | 15.953 ± 0.131 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | LP-base | Rust |
| --- | ---: | ---: | ---: |
| array | 4.992 ± 0.000 | 4.992 ± 0.000 | 5.594 ± 0.004 |
| large | 32.992 ± 0.000 | 32.992 ± 0.000 | 33.598 ± 0.000 |
| map | 4.992 ± 0.000 | 4.992 ± 0.000 | 5.559 ± 0.023 |
| reduce | 4.992 ± 0.000 | 4.992 ± 0.000 | 5.592 ± 0.006 |

Source [Native ARM64 Linux on 8df59fb](https://github.com/Myrmix456/LarProg/actions/runs/52418446071/job/162147952730). The arm64-arrays artifact includes raw JSON while retained by GitHub.
