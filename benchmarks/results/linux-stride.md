# LarProg benchmark report

2026-12-28T22:44:31.060560+00:00 · Linux-7.0.0-1020-azure-x86_64-with-glibc2.39 · AMD EPYC 9V45 96-Core Processor

LP larc 0.5.0 · Rust rustc 1.100.1 (20ddd0171 2026-11-25) · goose v2026.6 (runtime 7dae532b125a) · Clang Ubuntu clang version 18.1.3 (1ubuntu1) · backend Ubuntu clang version 18.1.3 (1ubuntu1)

Warmups 1 · samples 21 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 113.86 | 28440 |
| Rust | 6476.48 | 4549632 |
| Goose | 329.99 | 37944 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | Rust | Goose |
| --- | ---: | ---: | ---: |
| array | 3.074 ± 0.287 | 4.010 ± 0.372 | 4.254 ± 0.281 |
| large | 38.322 ± 1.011 | 54.913 ± 1.009 | 64.341 ± 1.707 |

Geometric mean LP / Goose excluding startup · 0.656×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | Rust | Goose |
| --- | ---: | ---: | ---: |
| array | 3.010 ± 0.282 | 3.882 ± 0.302 | 3.926 ± 0.220 |
| large | 38.245 ± 1.010 | 54.791 ± 0.990 | 64.216 ± 1.688 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | Rust | Goose |
| --- | ---: | ---: | ---: |
| array | 5.293 ± 0.000 | 6.008 ± 0.012 | 6.156 ± 0.012 |
| large | 33.293 ± 0.000 | 34.008 ± 0.059 | 34.648 ± 0.027 |

Geometric mean LP / Goose excluding startup · 0.909×. Lower values favor LP.

Source [Linux array benchmarks on 6e1454a](https://github.com/Myrmix456/LarProg/actions/runs/52401701009/job/162091533749). The linux-arrays artifact contains the raw JSON while retained by GitHub.
