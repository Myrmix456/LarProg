# LarProg benchmark report

2026-12-29T00:52:44.646738+00:00 · Linux-7.0.0-1020-azure-aarch64-with-glibc2.39 · aarch64

LP larc 0.5.0 · Rust rustc 1.100.1 (20ddd0171 2026-11-25) · backend Ubuntu clang version 18.1.3 (1ubuntu1)

Warmups 1 · samples 32 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 164.15 | 75648 |
| LP-base | 164.11 | 75648 |
| LP-nohint | 164.23 | 75648 |
| Rust | 966.12 | 4665512 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | LP-base | LP-nohint | Rust |
| --- | ---: | ---: | ---: | ---: |
| array | 3.476 ± 0.098 | 3.475 ± 0.080 | 3.448 ± 0.114 | 4.542 ± 0.138 |
| large | 14.297 ± 0.275 | 14.368 ± 0.379 | 32.481 ± 1.162 | 37.074 ± 0.518 |
| map | 4.475 ± 0.208 | 13.121 ± 0.284 | 4.398 ± 0.290 | 13.152 ± 0.214 |
| reduce | 2.563 ± 0.129 | 15.709 ± 0.113 | 2.588 ± 0.104 | 15.852 ± 0.070 |

## Process CPU time (ms)

Median ± MAD

| Case | LP | LP-base | LP-nohint | Rust |
| --- | ---: | ---: | ---: | ---: |
| array | 3.391 ± 0.097 | 3.391 ± 0.065 | 3.373 ± 0.112 | 4.440 ± 0.144 |
| large | 14.195 ± 0.267 | 14.268 ± 0.371 | 32.361 ± 1.162 | 36.968 ± 0.507 |
| map | 4.390 ± 0.202 | 13.024 ± 0.280 | 4.314 ± 0.288 | 13.059 ± 0.200 |
| reduce | 2.480 ± 0.127 | 15.596 ± 0.118 | 2.502 ± 0.101 | 15.752 ± 0.069 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | LP-base | LP-nohint | Rust |
| --- | ---: | ---: | ---: | ---: |
| array | 4.992 ± 0.000 | 4.992 ± 0.000 | 4.992 ± 0.000 | 5.598 ± 0.000 |
| large | 33.176 ± 0.031 | 33.203 ± 0.012 | 33.117 ± 0.000 | 33.582 ± 0.016 |
| map | 4.992 ± 0.000 | 4.992 ± 0.000 | 4.992 ± 0.000 | 5.596 ± 0.002 |
| reduce | 4.992 ± 0.000 | 4.992 ± 0.000 | 4.992 ± 0.000 | 5.598 ± 0.000 |

Median minor faults on the 32 MiB scan were 597 for LP and LP-base, 8,262 for LP-nohint and 8,273 for Rust. LP-nohint sets LARPROG_THP=0 and otherwise uses the LP build settings. LP-base disables the LarProg loop pass and retains the page hint.

Source [Native ARM64 Linux on d0605fc](https://github.com/Myrmix456/LarProg/actions/runs/52420402061/job/162154602451). Raw samples are in the arm64-arrays artifact while GitHub retains it.
