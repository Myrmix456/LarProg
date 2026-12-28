# LarProg benchmark report

2026-12-28T17:18:42.324526+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Rust rustc 1.99.1 (58cf8f9c3 2026-10-13) · go version go1.26.5 windows/amd64 · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 9 · standard inputs

## Baseline comparison · 0 regressions

Threshold 10% and more than three median absolute deviations (MAD). Single build times, zero medians and timings with fewer than three samples are informational.

| Language | Case | Metric | Before | After | Change | Status |
| --- | --- | --- | ---: | ---: | ---: | --- |
| LP | build | build_ms | 586.074 | 452.322 | -22.82% | informational |
| C | build | build_ms | 1458.180 | 1153.140 | -20.92% | informational |
| Rust | build | build_ms | 839.547 | 687.525 | -18.11% | informational |
| Go | build | build_ms | 1196.264 | 1020.103 | -14.73% | informational |
| Zig | build | build_ms | 16710.184 | 13917.262 | -16.71% | informational |
| Goose | build | build_ms | 1807.587 | 2133.787 | +18.05% | informational |
| LP | startup | wall_ms | 13.470 | 10.954 | -18.68% | improvement |
| LP | startup | cpu_ms | 0.000 | 0.000 | n/a | informational |
| C | startup | cpu_ms | 15.625 | 0.000 | -100.00% | informational |
| Rust | startup | wall_ms | 14.007 | 11.672 | -16.67% | noisy |
| Rust | startup | cpu_ms | 15.625 | 0.000 | -100.00% | informational |
| Go | startup | wall_ms | 16.876 | 14.060 | -16.69% | noisy |
| Go | startup | cpu_ms | 0.000 | 0.000 | n/a | informational |
| Zig | startup | wall_ms | 17.394 | 11.481 | -34.00% | noisy |
| Zig | startup | cpu_ms | 15.625 | 0.000 | -100.00% | informational |
| Goose | startup | wall_ms | 23.533 | 11.159 | -52.58% | improvement |
| Goose | startup | cpu_ms | 15.625 | 0.000 | -100.00% | informational |
| LP | fib | wall_ms | 173.146 | 155.406 | -10.25% | noisy |
| LP | fib | cpu_ms | 171.875 | 140.625 | -18.18% | noisy |
| C | fib | wall_ms | 178.575 | 154.515 | -13.47% | improvement |
| Rust | fib | wall_ms | 177.951 | 159.671 | -10.27% | noisy |
| Go | fib | wall_ms | 325.212 | 290.033 | -10.82% | noisy |
| Zig | fib | wall_ms | 177.231 | 154.550 | -12.80% | improvement |
| Goose | fib | cpu_ms | 203.125 | 171.875 | -15.38% | improvement |
| LP | math | wall_ms | 134.602 | 120.007 | -10.84% | noisy |
| LP | math | cpu_ms | 125.000 | 109.375 | -12.50% | improvement |
| C | math | cpu_ms | 125.000 | 109.375 | -12.50% | noisy |
| Rust | math | cpu_ms | 125.000 | 109.375 | -12.50% | improvement |
| Go | math | cpu_ms | 140.625 | 125.000 | -11.11% | improvement |
| LP | sort | wall_ms | 392.016 | 323.679 | -17.43% | improvement |
| LP | sort | cpu_ms | 375.000 | 312.500 | -16.67% | improvement |
| C | sort | wall_ms | 56.919 | 47.679 | -16.23% | improvement |
| Rust | sort | wall_ms | 66.450 | 54.740 | -17.62% | improvement |
| Rust | sort | cpu_ms | 62.500 | 46.875 | -25.00% | improvement |
| Go | sort | wall_ms | 53.617 | 43.415 | -19.03% | improvement |
| Go | sort | cpu_ms | 46.875 | 31.250 | -33.33% | improvement |
| Zig | sort | wall_ms | 63.985 | 54.667 | -14.56% | improvement |
| Zig | sort | cpu_ms | 62.500 | 46.875 | -25.00% | improvement |
| Goose | sort | wall_ms | 53.800 | 45.370 | -15.67% | improvement |
| Go | array | cpu_ms | 31.250 | 15.625 | -50.00% | improvement |
| Rust | large | cpu_ms | 109.375 | 93.750 | -14.29% | noisy |
| LP | text | cpu_ms | 78.125 | 62.500 | -20.00% | improvement |
| Go | text | wall_ms | 25.754 | 30.393 | +18.01% | noisy |
| Go | text | cpu_ms | 31.250 | 15.625 | -50.00% | improvement |
| C | alloc | wall_ms | 72.487 | 80.245 | +10.70% | noisy |
| Go | alloc | peak_bytes | 22188032.000 | 12554240.000 | -43.42% | noisy |
| Zig | alloc | cpu_ms | 62.500 | 78.125 | +25.00% | noisy |

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 452.32 | 232960 |
| C | 1153.14 | 221184 |
| Rust | 687.52 | 172032 |
| Go | 1020.10 | 2606592 |
| Zig | 13917.26 | 873472 |
| Goose | 2133.79 | 232960 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | C | Rust | Go | Zig | Goose |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| startup | 10.954 ± 0.397 | 12.597 ± 0.940 | 11.672 ± 0.436 | 14.060 ± 1.033 | 11.481 ± 0.821 | 11.159 ± 0.409 |
| fib | 155.406 ± 7.731 | 154.515 ± 5.668 | 159.671 ± 6.299 | 290.033 ± 11.780 | 154.550 ± 4.474 | 187.623 ± 3.239 |
| math | 120.007 ± 5.100 | 116.958 ± 2.993 | 123.317 ± 4.100 | 136.197 ± 4.725 | 107.802 ± 3.326 | 113.151 ± 3.680 |
| sort | 323.679 ± 11.392 | 47.679 ± 1.240 | 54.740 ± 3.033 | 43.415 ± 1.404 | 54.667 ± 1.896 | 45.370 ± 1.456 |
| array | 25.937 ± 4.603 | 21.135 ± 1.640 | 20.443 ± 1.394 | 25.653 ± 0.899 | 22.547 ± 4.063 | 20.338 ± 1.251 |
| large | 143.649 ± 2.069 | 105.362 ± 5.000 | 106.303 ± 5.366 | 112.072 ± 4.647 | 105.872 ± 3.577 | 128.025 ± 8.422 |
| text | 69.266 ± 3.208 | 23.402 ± 1.006 | 24.337 ± 1.704 | 30.393 ± 3.384 | 24.347 ± 1.793 | 28.729 ± 4.900 |
| alloc | 115.310 ± 7.684 | 80.245 ± 5.558 | 93.407 ± 2.054 | 127.925 ± 2.431 | 79.729 ± 6.956 | 68.844 ± 4.486 |
| threads | 103.721 ± 13.416 | 88.853 ± 8.422 | 92.625 ± 3.850 | 106.903 ± 7.800 | 84.715 ± 10.692 | 97.298 ± 4.863 |

Geometric mean LP / Goose excluding startup · 1.579×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | C | Rust | Go | Zig | Goose |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| startup | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 |
| fib | 140.625 ± 15.625 | 156.250 ± 15.625 | 156.250 ± 15.625 | 296.875 ± 15.625 | 156.250 ± 15.625 | 171.875 ± 0.000 |
| math | 109.375 ± 0.000 | 109.375 ± 15.625 | 109.375 ± 0.000 | 125.000 ± 0.000 | 109.375 ± 0.000 | 109.375 ± 0.000 |
| sort | 312.500 ± 0.000 | 46.875 ± 0.000 | 46.875 ± 0.000 | 31.250 ± 0.000 | 46.875 ± 0.000 | 46.875 ± 0.000 |
| array | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| large | 140.625 ± 0.000 | 93.750 ± 0.000 | 93.750 ± 0.000 | 109.375 ± 0.000 | 93.750 ± 0.000 | 109.375 ± 15.625 |
| text | 62.500 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| alloc | 109.375 ± 15.625 | 62.500 ± 15.625 | 78.125 ± 0.000 | 156.250 ± 31.250 | 78.125 ± 0.000 | 62.500 ± 15.625 |
| threads | 156.250 ± 15.625 | 156.250 ± 15.625 | 156.250 ± 0.000 | 203.125 ± 15.625 | 140.625 ± 15.625 | 171.875 ± 15.625 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | C | Rust | Go | Zig | Goose |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| startup | 4.074 ± 0.000 | 4.066 ± 0.000 | 4.199 ± 0.000 | 5.742 ± 0.039 | 4.090 ± 0.000 | 4.055 ± 0.000 |
| fib | 4.078 ± 0.000 | 4.062 ± 0.000 | 4.199 ± 0.000 | 5.801 ± 0.051 | 4.090 ± 0.000 | 4.051 ± 0.000 |
| math | 4.074 ± 0.000 | 4.062 ± 0.004 | 4.199 ± 0.000 | 5.730 ± 0.000 | 4.086 ± 0.000 | 4.055 ± 0.000 |
| sort | 4.184 ± 0.004 | 4.172 ± 0.004 | 4.180 ± 0.000 | 5.855 ± 0.008 | 4.195 ± 0.000 | 4.180 ± 0.000 |
| array | 7.598 ± 0.000 | 7.590 ± 0.000 | 7.730 ± 0.004 | 10.805 ± 0.020 | 7.609 ± 0.004 | 8.113 ± 0.004 |
| large | 35.598 ± 0.000 | 35.590 ± 0.000 | 35.734 ± 0.000 | 38.816 ± 0.035 | 35.613 ± 0.000 | 36.117 ± 0.000 |
| text | 4.078 ± 0.000 | 4.070 ± 0.000 | 4.203 ± 0.004 | 5.746 ± 0.020 | 4.090 ± 0.000 | 4.059 ± 0.000 |
| alloc | 4.180 ± 0.000 | 4.176 ± 0.000 | 4.293 ± 0.000 | 11.973 ± 0.449 | 4.191 ± 0.000 | 4.059 ± 0.000 |
| threads | 4.102 ± 0.004 | 4.086 ± 0.000 | 4.246 ± 0.000 | 5.797 ± 0.012 | 4.098 ± 0.000 | 4.074 ± 0.000 |

Geometric mean LP / Goose excluding startup · 0.997×. Lower values favor LP.

## Compiler profile · suite

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| native_backend | 546164 | 66592 |
| read_ir | 17618 | 1481 |
| load_parse | 4336 | 256 |
| llvm_ir | 2935 | 211 |
| symbols | 345 | 34 |
| types_constants | 283 | 42 |
| mir | 265 | 27 |
| semantic | 116 | 16 |
| ownership | 85 | 9 |

## Compiler profile · compiler

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| load_parse | 29971 | 2199 |
| symbols | 14076 | 1144 |
| types_constants | 9163 | 708 |
| mir | 7780 | 670 |
| semantic | 6147 | 369 |
| ownership | 2766 | 188 |

Baseline measured 2026-12-28T17:15:16.812075+00:00.
No baseline for compiler phases. Phase timings are informational.
