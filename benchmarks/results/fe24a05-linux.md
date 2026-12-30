# LarProg benchmark report

2026-12-30T00:18:10.977889+00:00 · Linux-7.0.0-1020-azure-x86_64-with-glibc2.39 · AMD EPYC 7763 64-Core Processor

LP larc 0.5.0 · Rust rustc 1.100.1 (20ddd0171 2026-11-25) · go version go1.26.11 linux/amd64 · goose v2026.6 (runtime 7dae532b125a) · Clang Ubuntu clang version 18.1.3 (1ubuntu1) · backend Ubuntu clang version 18.1.3 (1ubuntu1)

Warmups 1 · samples 12 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 264.29 | 41272 |
| Rust | 314.35 | 4550608 |
| Go | 8048.18 | 2536735 |
| Goose | 446.38 | 42040 |

Rebuilds after initial build · 4 fresh output directories per language

| Language | Median (ms) | MAD (ms) |
| --- | ---: | ---: |
| LP | 264.13 | 0.00 |
| Rust | 314.27 | 0.01 |
| Go | 164.60 | 0.35 |
| Goose | 446.29 | 0.01 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 0.683 ± 0.026 | 0.860 ± 0.005 | 1.485 ± 0.020 | 0.977 ± 0.028 |
| fib | 0.720 ± 0.011 | 112.410 ± 0.122 | 228.148 ± 1.577 | 129.445 ± 3.031 |
| math | 50.565 ± 0.047 | 91.213 ± 0.028 | 101.934 ± 0.069 | 92.971 ± 0.251 |
| sort | 14.302 ± 0.029 | 22.521 ± 0.468 | 24.347 ± 0.380 | 38.638 ± 1.401 |
| array | 4.061 ± 0.212 | 4.906 ± 0.230 | 7.974 ± 0.435 | 6.533 ± 0.270 |
| large | 39.220 ± 0.121 | 51.760 ± 0.470 | 50.499 ± 0.768 | 64.255 ± 3.072 |
| text | 3.211 ± 0.046 | 7.614 ± 0.056 | 8.912 ± 0.298 | 9.214 ± 0.154 |
| alloc | 10.238 ± 0.023 | 39.937 ± 0.040 | 65.395 ± 1.951 | 50.082 ± 0.666 |
| threads | 30.870 ± 0.069 | 55.351 ± 0.038 | 62.281 ± 0.220 | 57.303 ± 0.420 |
| text-long | 25.328 ± 0.048 | 67.536 ± 0.223 | 71.461 ± 0.126 | 84.935 ± 0.558 |
| map | 4.047 ± 0.101 | 10.308 ± 0.184 | 28.349 ± 1.478 | 13.378 ± 1.434 |
| reduce | 2.908 ± 0.074 | 9.725 ± 0.193 | 28.895 ± 0.916 | 12.424 ± 0.436 |

Geometric mean LP / Rust excluding startup · 0.321×. Lower values favor LP.

Geometric mean LP / Go excluding startup · 0.218×. Lower values favor LP.

Geometric mean LP / Goose excluding startup · 0.258×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 0.617 ± 0.025 | 0.792 ± 0.007 | 1.723 ± 0.055 | 0.904 ± 0.020 |
| fib | 0.645 ± 0.008 | 112.317 ± 0.111 | 229.245 ± 1.469 | 129.329 ± 3.169 |
| math | 50.481 ± 0.030 | 91.109 ± 0.031 | 102.726 ± 0.119 | 92.782 ± 0.164 |
| sort | 14.227 ± 0.029 | 22.430 ± 0.452 | 25.075 ± 0.425 | 38.193 ± 1.447 |
| array | 3.989 ± 0.213 | 4.827 ± 0.213 | 8.697 ± 0.441 | 6.364 ± 0.307 |
| large | 39.123 ± 0.120 | 51.648 ± 0.460 | 52.014 ± 0.614 | 64.147 ± 3.083 |
| text | 3.143 ± 0.038 | 7.526 ± 0.049 | 9.499 ± 0.103 | 9.128 ± 0.093 |
| alloc | 10.156 ± 0.018 | 39.846 ± 0.042 | 90.070 ± 4.043 | 49.959 ± 0.637 |
| threads | 60.818 ± 0.079 | 109.630 ± 0.111 | 123.287 ± 0.442 | 111.939 ± 0.675 |
| text-long | 25.247 ± 0.047 | 67.386 ± 0.239 | 72.195 ± 0.160 | 84.787 ± 0.585 |
| map | 3.978 ± 0.107 | 10.230 ± 0.185 | 28.801 ± 1.208 | 13.295 ± 1.441 |
| reduce | 2.835 ± 0.070 | 9.634 ± 0.183 | 30.261 ± 1.086 | 12.178 ± 0.359 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 1.551 ± 0.000 | 2.004 ± 0.000 | 2.012 ± 0.000 | 1.973 ± 0.008 |
| fib | 1.551 ± 0.000 | 2.004 ± 0.002 | 2.012 ± 0.000 | 2.580 ± 0.051 |
| math | 1.551 ± 0.000 | 2.004 ± 0.002 | 2.012 ± 0.012 | 2.568 ± 0.010 |
| sort | 1.676 ± 0.000 | 2.129 ± 0.000 | 2.211 ± 0.062 | 2.064 ± 0.014 |
| array | 5.301 ± 0.000 | 5.820 ± 0.004 | 6.262 ± 0.000 | 5.926 ± 0.000 |
| large | 33.301 ± 0.000 | 33.820 ± 0.000 | 34.262 ± 0.012 | 34.582 ± 0.018 |
| text | 1.551 ± 0.000 | 2.004 ± 0.000 | 2.012 ± 0.000 | 1.939 ± 0.018 |
| alloc | 1.551 ± 0.000 | 2.004 ± 0.000 | 8.043 ± 0.395 | 2.568 ± 0.006 |
| threads | 1.613 ± 0.000 | 2.262 ± 0.029 | 2.012 ± 0.051 | 2.131 ± 0.041 |
| text-long | 1.551 ± 0.000 | 2.004 ± 0.002 | 2.012 ± 0.012 | 2.625 ± 0.047 |
| map | 5.301 ± 0.000 | 5.820 ± 0.000 | 6.273 ± 0.012 | 5.926 ± 0.000 |
| reduce | 5.301 ± 0.000 | 5.820 ± 0.000 | 6.262 ± 0.023 | 5.926 ± 0.014 |

Geometric mean LP / Rust excluding startup · 0.822×. Lower values favor LP.

Geometric mean LP / Go excluding startup · 0.713×. Lower values favor LP.

Geometric mean LP / Goose excluding startup · 0.753×. Lower values favor LP.

## Compiler profile · suite

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| native_backend | 217591 | 522 |
| load_parse | 7708.5 | 48 |
| llvm_ir | 3558.5 | 22 |
| mir | 519 | 9.5 |
| symbols | 449 | 8 |
| types_constants | 293.5 | 7.5 |
| semantic | 260 | 9.5 |
| ownership | 86 | 2 |
| read_ir | 1 | 0 |

## Compiler profile · compiler

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| load_parse | 14584 | 68 |
| mir | 10495 | 88 |
| symbols | 9307 | 101 |
| types_constants | 8287 | 72 |
| semantic | 5673.5 | 57.5 |
| ownership | 2020 | 9 |
