# LarProg benchmark report

2026-12-29T14:14:44.161616+00:00 · Linux-7.0.0-1020-azure-x86_64-with-glibc2.39 · AMD EPYC 9V74 80-Core Processor

LP larc 0.5.0 · Rust rustc 1.100.1 (20ddd0171 2026-11-25) · go version go1.26.11 linux/amd64 · goose v2026.6 (runtime 7dae532b125a) · Clang Ubuntu clang version 18.1.3 (1ubuntu1) · backend Ubuntu clang version 18.1.3 (1ubuntu1)

Warmups 1 · samples 12 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 214.15 | 36912 |
| Rust | 264.37 | 4550608 |
| Go | 9645.17 | 2536735 |
| Goose | 346.38 | 42040 |

Rebuilds after initial build · 4 fresh output directories per language

| Language | Median (ms) | MAD (ms) |
| --- | ---: | ---: |
| LP | 214.26 | 0.05 |
| Rust | 264.35 | 0.03 |
| Go | 164.35 | 0.26 |
| Goose | 371.54 | 25.12 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 0.602 ± 0.016 | 0.767 ± 0.014 | 1.332 ± 0.045 | 0.800 ± 0.010 |
| fib | 0.631 ± 0.011 | 90.811 ± 0.045 | 196.842 ± 0.347 | 108.541 ± 1.039 |
| math | 44.496 ± 0.031 | 80.212 ± 0.035 | 89.474 ± 0.084 | 81.415 ± 0.065 |
| sort | 18.623 ± 0.042 | 18.972 ± 0.096 | 20.722 ± 0.297 | 32.462 ± 0.369 |
| array | 3.566 ± 0.327 | 4.501 ± 0.383 | 6.654 ± 0.884 | 5.912 ± 0.291 |
| large | 41.647 ± 0.270 | 54.912 ± 0.352 | 55.983 ± 0.713 | 64.986 ± 0.595 |
| text | 2.793 ± 0.011 | 6.703 ± 0.076 | 7.841 ± 0.181 | 8.215 ± 0.117 |
| alloc | 6.728 ± 0.022 | 32.235 ± 0.027 | 54.361 ± 0.966 | 39.446 ± 0.237 |
| threads | 27.177 ± 0.056 | 48.723 ± 0.045 | 55.075 ± 0.442 | 50.568 ± 0.283 |
| text-long | 22.275 ± 0.023 | 58.922 ± 0.222 | 60.020 ± 0.082 | 74.828 ± 0.179 |
| map | 3.343 ± 0.032 | 8.395 ± 0.099 | 24.048 ± 0.776 | 11.092 ± 1.850 |
| reduce | 2.587 ± 0.178 | 8.088 ± 0.167 | 23.989 ± 0.788 | 10.057 ± 0.399 |

Geometric mean LP / Rust excluding startup · 0.331×. Lower values favor LP.

Geometric mean LP / Go excluding startup · 0.223×. Lower values favor LP.

Geometric mean LP / Goose excluding startup · 0.268×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 0.542 ± 0.014 | 0.695 ± 0.019 | 1.466 ± 0.045 | 0.732 ± 0.010 |
| fib | 0.558 ± 0.013 | 90.677 ± 0.042 | 197.737 ± 0.341 | 108.284 ± 0.991 |
| math | 44.391 ± 0.030 | 80.077 ± 0.051 | 90.078 ± 0.056 | 81.280 ± 0.048 |
| sort | 18.542 ± 0.049 | 18.882 ± 0.091 | 21.198 ± 0.303 | 32.291 ± 0.356 |
| array | 3.504 ± 0.329 | 4.430 ± 0.361 | 6.994 ± 0.602 | 5.787 ± 0.204 |
| large | 41.559 ± 0.255 | 54.776 ± 0.355 | 57.035 ± 0.670 | 64.862 ± 0.599 |
| text | 2.726 ± 0.013 | 6.627 ± 0.075 | 8.188 ± 0.069 | 8.090 ± 0.089 |
| alloc | 6.662 ± 0.015 | 32.146 ± 0.025 | 72.936 ± 1.875 | 39.350 ± 0.233 |
| threads | 53.413 ± 0.070 | 96.302 ± 0.070 | 108.617 ± 0.488 | 98.356 ± 0.505 |
| text-long | 22.195 ± 0.026 | 58.799 ± 0.220 | 60.588 ± 0.090 | 74.724 ± 0.181 |
| map | 3.258 ± 0.036 | 8.311 ± 0.102 | 24.987 ± 0.755 | 10.770 ± 1.866 |
| reduce | 2.521 ± 0.068 | 8.009 ± 0.165 | 24.509 ± 0.851 | 9.967 ± 0.399 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 1.734 ± 0.000 | 2.154 ± 0.025 | 1.914 ± 0.000 | 2.047 ± 0.000 |
| fib | 1.734 ± 0.000 | 2.197 ± 0.029 | 1.914 ± 0.000 | 2.664 ± 0.008 |
| math | 1.734 ± 0.000 | 2.156 ± 0.016 | 2.098 ± 0.000 | 2.643 ± 0.021 |
| sort | 1.859 ± 0.000 | 2.305 ± 0.014 | 2.223 ± 0.000 | 2.283 ± 0.012 |
| array | 5.297 ± 0.000 | 6.008 ± 0.004 | 6.348 ± 0.092 | 6.166 ± 0.006 |
| large | 33.297 ± 0.000 | 34.008 ± 0.000 | 34.348 ± 0.000 | 34.648 ± 0.021 |
| text | 1.734 ± 0.000 | 2.158 ± 0.023 | 2.039 ± 0.000 | 2.166 ± 0.006 |
| alloc | 1.734 ± 0.000 | 2.154 ± 0.021 | 7.914 ± 0.367 | 2.639 ± 0.020 |
| threads | 1.734 ± 0.002 | 2.316 ± 0.000 | 2.098 ± 0.000 | 2.348 ± 0.008 |
| text-long | 1.734 ± 0.000 | 2.178 ± 0.031 | 2.098 ± 0.000 | 2.662 ± 0.031 |
| map | 5.297 ± 0.000 | 6.008 ± 0.004 | 6.410 ± 0.062 | 6.150 ± 0.021 |
| reduce | 5.297 ± 0.000 | 6.020 ± 0.027 | 6.348 ± 0.029 | 6.158 ± 0.012 |

Geometric mean LP / Rust excluding startup · 0.832×. Lower values favor LP.

Geometric mean LP / Go excluding startup · 0.754×. Lower values favor LP.

Geometric mean LP / Goose excluding startup · 0.767×. Lower values favor LP.

## Compiler profile · suite

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| native_backend | 158462 | 943.5 |
| load_parse | 5016 | 44.5 |
| llvm_ir | 2318 | 13.5 |
| mir | 392.5 | 8.5 |
| symbols | 326.5 | 8 |
| types_constants | 197.5 | 4 |
| semantic | 151.5 | 3.5 |
| ownership | 62.5 | 1.5 |
| read_ir | 2 | 0.5 |

## Compiler profile · compiler

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| load_parse | 10233 | 54.5 |
| mir | 9007.5 | 29.5 |
| symbols | 7334 | 65 |
| types_constants | 6211 | 60.5 |
| semantic | 3987 | 28.5 |
| ownership | 1499 | 11 |
