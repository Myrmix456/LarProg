# LarProg benchmark report

2026-12-28T22:16:33.212582+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Rust rustc 1.99.1 (58cf8f9c3 2026-10-13) · go version go1.26.5 windows/amd64 · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 9 · standard inputs

## Baseline comparison · 0 regressions

Threshold 10% and more than three median absolute deviations (MAD). Single build times, zero medians and timings with fewer than three samples are informational.

| Language | Case | Metric | Before | After | Change | Status |
| --- | --- | --- | ---: | ---: | ---: | --- |
| LP | build | build_ms | 822.733 | 503.431 | -38.81% | informational |
| C | build | build_ms | 1834.091 | 1207.826 | -34.15% | informational |
| Rust | build | build_ms | 1074.014 | 1084.305 | +0.96% | informational |
| Go | build | build_ms | 1705.797 | 1218.470 | -28.57% | informational |
| Zig | build | build_ms | 25951.276 | 13637.123 | -47.45% | informational |
| Goose | build | build_ms | 2811.210 | 1446.475 | -48.55% | informational |
| LP | startup | wall_ms | 20.504 | 10.647 | -48.07% | noisy |
| LP | startup | cpu_ms | 15.625 | 0.000 | -100.00% | informational |
| C | startup | wall_ms | 17.263 | 10.117 | -41.39% | noisy |
| C | startup | cpu_ms | 15.625 | 0.000 | -100.00% | informational |
| Rust | startup | wall_ms | 18.858 | 11.201 | -40.60% | noisy |
| Rust | startup | cpu_ms | 15.625 | 0.000 | -100.00% | informational |
| Go | startup | wall_ms | 24.085 | 13.524 | -43.85% | noisy |
| Go | startup | cpu_ms | 15.625 | 0.000 | -100.00% | informational |
| Zig | startup | wall_ms | 21.530 | 10.193 | -52.66% | noisy |
| Zig | startup | cpu_ms | 15.625 | 0.000 | -100.00% | informational |
| Goose | startup | wall_ms | 19.919 | 9.927 | -50.16% | improvement |
| LP | fib | wall_ms | 217.764 | 136.177 | -37.47% | improvement |
| LP | fib | cpu_ms | 218.750 | 140.625 | -35.71% | improvement |
| C | fib | wall_ms | 243.175 | 145.951 | -39.98% | noisy |
| C | fib | cpu_ms | 218.750 | 140.625 | -35.71% | noisy |
| Rust | fib | wall_ms | 204.608 | 146.158 | -28.57% | improvement |
| Rust | fib | cpu_ms | 203.125 | 140.625 | -30.77% | noisy |
| Go | fib | wall_ms | 395.693 | 250.235 | -36.76% | improvement |
| Go | fib | cpu_ms | 390.625 | 250.000 | -36.00% | improvement |
| Zig | fib | wall_ms | 204.147 | 142.596 | -30.15% | improvement |
| Zig | fib | cpu_ms | 187.500 | 140.625 | -25.00% | noisy |
| Goose | fib | wall_ms | 244.962 | 174.430 | -28.79% | noisy |
| Goose | fib | cpu_ms | 234.375 | 156.250 | -33.33% | noisy |
| LP | math | wall_ms | 146.593 | 67.661 | -53.84% | improvement |
| LP | math | cpu_ms | 140.625 | 62.500 | -55.56% | improvement |
| C | math | wall_ms | 134.810 | 99.594 | -26.12% | improvement |
| C | math | cpu_ms | 125.000 | 93.750 | -25.00% | improvement |
| Rust | math | wall_ms | 154.201 | 110.011 | -28.66% | noisy |
| Rust | math | cpu_ms | 140.625 | 93.750 | -33.33% | noisy |
| Go | math | wall_ms | 179.085 | 117.391 | -34.45% | improvement |
| Go | math | cpu_ms | 156.250 | 109.375 | -30.00% | improvement |
| Zig | math | wall_ms | 133.819 | 86.853 | -35.10% | improvement |
| Zig | math | cpu_ms | 125.000 | 93.750 | -25.00% | noisy |
| Goose | math | wall_ms | 147.113 | 96.254 | -34.57% | improvement |
| Goose | math | cpu_ms | 140.625 | 93.750 | -33.33% | noisy |
| LP | sort | wall_ms | 34.632 | 26.663 | -23.01% | noisy |
| LP | sort | cpu_ms | 31.250 | 15.625 | -50.00% | improvement |
| C | sort | wall_ms | 55.842 | 45.236 | -18.99% | improvement |
| Rust | sort | wall_ms | 65.084 | 58.249 | -10.50% | noisy |
| Rust | sort | cpu_ms | 62.500 | 46.875 | -25.00% | improvement |
| Go | sort | wall_ms | 56.180 | 41.464 | -26.19% | improvement |
| Go | sort | cpu_ms | 46.875 | 31.250 | -33.33% | improvement |
| Zig | sort | wall_ms | 63.105 | 48.037 | -23.88% | noisy |
| Goose | sort | wall_ms | 53.016 | 41.989 | -20.80% | improvement |
| Goose | sort | cpu_ms | 46.875 | 31.250 | -33.33% | improvement |
| LP | array | wall_ms | 24.701 | 21.069 | -14.70% | noisy |
| C | array | wall_ms | 23.207 | 20.549 | -11.45% | noisy |
| Rust | array | wall_ms | 25.448 | 18.153 | -28.67% | noisy |
| Go | array | wall_ms | 33.197 | 20.244 | -39.02% | improvement |
| Go | array | cpu_ms | 31.250 | 15.625 | -50.00% | improvement |
| Zig | array | wall_ms | 28.990 | 19.309 | -33.39% | noisy |
| Goose | array | wall_ms | 24.242 | 16.170 | -33.30% | improvement |
| LP | large | wall_ms | 130.329 | 97.142 | -25.46% | improvement |
| LP | large | cpu_ms | 125.000 | 93.750 | -25.00% | improvement |
| C | large | wall_ms | 127.831 | 91.442 | -28.47% | improvement |
| C | large | cpu_ms | 125.000 | 93.750 | -25.00% | improvement |
| Rust | large | wall_ms | 126.324 | 98.874 | -21.73% | improvement |
| Rust | large | cpu_ms | 109.375 | 93.750 | -14.29% | noisy |
| Go | large | wall_ms | 127.750 | 100.579 | -21.27% | improvement |
| Go | large | cpu_ms | 125.000 | 93.750 | -25.00% | noisy |
| Zig | large | wall_ms | 124.301 | 96.632 | -22.26% | improvement |
| Zig | large | cpu_ms | 109.375 | 93.750 | -14.29% | improvement |
| Goose | large | wall_ms | 143.720 | 110.117 | -23.38% | improvement |
| Goose | large | cpu_ms | 140.625 | 93.750 | -33.33% | improvement |
| LP | text | wall_ms | 28.001 | 19.532 | -30.25% | improvement |
| C | text | wall_ms | 27.675 | 19.202 | -30.62% | improvement |
| Rust | text | wall_ms | 27.469 | 18.555 | -32.45% | improvement |
| Go | text | wall_ms | 30.673 | 21.164 | -31.00% | improvement |
| Goose | text | cpu_ms | 31.250 | 15.625 | -50.00% | improvement |
| LP | alloc | wall_ms | 101.544 | 49.970 | -50.79% | improvement |
| LP | alloc | cpu_ms | 109.375 | 46.875 | -57.14% | improvement |
| C | alloc | wall_ms | 87.715 | 57.180 | -34.81% | improvement |
| C | alloc | cpu_ms | 78.125 | 46.875 | -40.00% | noisy |
| Rust | alloc | wall_ms | 103.113 | 68.021 | -34.03% | improvement |
| Rust | alloc | cpu_ms | 93.750 | 62.500 | -33.33% | noisy |
| Go | alloc | wall_ms | 159.252 | 104.899 | -34.13% | improvement |
| Go | alloc | peak_bytes | 24555520.000 | 19570688.000 | -20.30% | noisy |
| Go | alloc | cpu_ms | 187.500 | 125.000 | -33.33% | improvement |
| Zig | alloc | wall_ms | 94.819 | 61.886 | -34.73% | noisy |
| Zig | alloc | cpu_ms | 78.125 | 46.875 | -40.00% | noisy |
| Goose | alloc | wall_ms | 83.614 | 59.733 | -28.56% | noisy |
| Goose | alloc | cpu_ms | 78.125 | 46.875 | -40.00% | noisy |
| LP | threads | wall_ms | 137.684 | 45.902 | -66.66% | improvement |
| LP | threads | cpu_ms | 218.750 | 78.125 | -64.29% | improvement |
| C | threads | wall_ms | 123.532 | 70.302 | -43.09% | improvement |
| C | threads | cpu_ms | 218.750 | 125.000 | -42.86% | improvement |
| Rust | threads | wall_ms | 139.166 | 70.785 | -49.14% | improvement |
| Rust | threads | cpu_ms | 218.750 | 125.000 | -42.86% | improvement |
| Go | threads | wall_ms | 132.878 | 80.457 | -39.45% | improvement |
| Go | threads | cpu_ms | 218.750 | 140.625 | -35.71% | improvement |
| Zig | threads | wall_ms | 110.779 | 72.903 | -34.19% | improvement |
| Zig | threads | cpu_ms | 171.875 | 109.375 | -36.36% | improvement |
| Goose | threads | wall_ms | 129.686 | 69.600 | -46.33% | improvement |
| Goose | threads | cpu_ms | 218.750 | 109.375 | -50.00% | improvement |
| LP | compiler/suite | load_parse_us | 6533.000 | 4486.000 | -31.33% | improvement |
| LP | compiler/suite | symbols_us | 582.000 | 328.000 | -43.64% | noisy |
| LP | compiler/suite | semantic_us | 176.000 | 120.000 | -31.82% | improvement |
| LP | compiler/suite | types_constants_us | 367.000 | 252.000 | -31.34% | improvement |
| LP | compiler/suite | ownership_us | 114.000 | 79.000 | -30.70% | improvement |
| LP | compiler/suite | mir_us | 359.000 | 234.000 | -34.82% | improvement |
| LP | compiler/suite | llvm_ir_us | 5709.000 | 3722.000 | -34.80% | improvement |
| LP | compiler/suite | read_ir_us | 17498.000 | 10274.000 | -41.28% | improvement |
| LP | compiler/suite | native_backend_us | 778460.000 | 485567.000 | -37.62% | improvement |
| LP | compiler/compiler | load_parse_us | 46314.000 | 32144.000 | -30.60% | improvement |
| LP | compiler/compiler | symbols_us | 18170.000 | 13600.000 | -25.15% | improvement |
| LP | compiler/compiler | semantic_us | 7003.000 | 5285.000 | -24.53% | improvement |
| LP | compiler/compiler | types_constants_us | 10267.000 | 7400.000 | -27.92% | improvement |
| LP | compiler/compiler | ownership_us | 3543.000 | 2457.000 | -30.65% | improvement |
| LP | compiler/compiler | mir_us | 9118.000 | 7029.000 | -22.91% | improvement |

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 503.43 | 233472 |
| C | 1207.83 | 221184 |
| Rust | 1084.31 | 172032 |
| Go | 1218.47 | 2606592 |
| Zig | 13637.12 | 873472 |
| Goose | 1446.48 | 232960 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | C | Rust | Go | Zig | Goose |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| startup | 10.647 ± 1.670 | 10.117 ± 0.639 | 11.201 ± 1.842 | 13.524 ± 1.537 | 10.193 ± 0.926 | 9.927 ± 0.584 |
| fib | 136.177 ± 9.317 | 145.951 ± 6.497 | 146.158 ± 3.167 | 250.235 ± 8.477 | 142.596 ± 5.899 | 174.430 ± 1.247 |
| math | 67.661 ± 2.522 | 99.594 ± 2.666 | 110.011 ± 4.202 | 117.391 ± 4.631 | 86.853 ± 3.031 | 96.254 ± 5.029 |
| sort | 26.663 ± 1.123 | 45.236 ± 3.304 | 58.249 ± 3.094 | 41.464 ± 2.079 | 48.037 ± 1.653 | 41.989 ± 2.605 |
| array | 21.069 ± 3.295 | 20.549 ± 4.885 | 18.153 ± 2.923 | 20.244 ± 0.758 | 19.309 ± 3.794 | 16.170 ± 1.527 |
| large | 97.142 ± 1.730 | 91.442 ± 1.770 | 98.874 ± 4.612 | 100.579 ± 1.550 | 96.632 ± 1.776 | 110.117 ± 2.067 |
| text | 19.532 ± 0.979 | 19.202 ± 1.691 | 18.555 ± 0.670 | 21.164 ± 1.272 | 26.849 ± 1.008 | 27.735 ± 3.653 |
| alloc | 49.970 ± 1.540 | 57.180 ± 3.228 | 68.021 ± 2.393 | 104.899 ± 3.315 | 61.886 ± 3.106 | 59.733 ± 5.286 |
| threads | 45.902 ± 2.217 | 70.302 ± 5.415 | 70.785 ± 3.011 | 80.457 ± 2.682 | 72.903 ± 7.242 | 69.600 ± 3.481 |

Geometric mean LP / Goose excluding startup · 0.793×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | C | Rust | Go | Zig | Goose |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| startup | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 0.000 ± 0.000 | 15.625 ± 0.000 |
| fib | 140.625 ± 15.625 | 140.625 ± 15.625 | 140.625 ± 0.000 | 250.000 ± 15.625 | 140.625 ± 15.625 | 156.250 ± 15.625 |
| math | 62.500 ± 0.000 | 93.750 ± 0.000 | 93.750 ± 15.625 | 109.375 ± 0.000 | 93.750 ± 15.625 | 93.750 ± 0.000 |
| sort | 15.625 ± 0.000 | 46.875 ± 0.000 | 46.875 ± 0.000 | 31.250 ± 0.000 | 46.875 ± 0.000 | 31.250 ± 0.000 |
| array | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| large | 93.750 ± 0.000 | 93.750 ± 0.000 | 93.750 ± 15.625 | 93.750 ± 0.000 | 93.750 ± 0.000 | 93.750 ± 0.000 |
| text | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| alloc | 46.875 ± 0.000 | 46.875 ± 0.000 | 62.500 ± 0.000 | 125.000 ± 0.000 | 46.875 ± 0.000 | 46.875 ± 0.000 |
| threads | 78.125 ± 15.625 | 125.000 ± 0.000 | 125.000 ± 0.000 | 140.625 ± 15.625 | 109.375 ± 15.625 | 109.375 ± 0.000 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | C | Rust | Go | Zig | Goose |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| startup | 4.621 ± 0.000 | 4.609 ± 0.000 | 4.738 ± 0.000 | 6.246 ± 0.004 | 4.633 ± 0.000 | 4.598 ± 0.000 |
| fib | 4.617 ± 0.000 | 4.605 ± 0.004 | 4.738 ± 0.004 | 6.305 ± 0.047 | 4.629 ± 0.004 | 4.598 ± 0.000 |
| math | 4.617 ± 0.000 | 4.609 ± 0.000 | 4.738 ± 0.000 | 6.277 ± 0.004 | 4.629 ± 0.000 | 4.598 ± 0.000 |
| sort | 4.727 ± 0.004 | 4.715 ± 0.000 | 4.723 ± 0.004 | 6.453 ± 0.051 | 4.734 ± 0.000 | 4.723 ± 0.000 |
| array | 8.145 ± 0.000 | 8.137 ± 0.000 | 8.270 ± 0.004 | 11.316 ± 0.016 | 8.156 ± 0.000 | 8.656 ± 0.004 |
| large | 36.141 ± 0.000 | 36.133 ± 0.004 | 36.270 ± 0.004 | 39.371 ± 0.035 | 36.156 ± 0.000 | 36.656 ± 0.000 |
| text | 4.621 ± 0.000 | 4.613 ± 0.000 | 4.742 ± 0.000 | 6.301 ± 0.051 | 4.633 ± 0.000 | 4.602 ± 0.000 |
| alloc | 4.621 ± 0.000 | 4.715 ± 0.000 | 4.832 ± 0.004 | 18.664 ± 4.344 | 4.738 ± 0.000 | 4.602 ± 0.000 |
| threads | 4.645 ± 0.004 | 4.625 ± 0.004 | 4.789 ± 0.004 | 6.402 ± 0.051 | 4.637 ± 0.000 | 4.617 ± 0.000 |

Geometric mean LP / Goose excluding startup · 0.994×. Lower values favor LP.

## Compiler profile · suite

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| native_backend | 485567 | 8979 |
| read_ir | 10274 | 948 |
| load_parse | 4486 | 307 |
| llvm_ir | 3722 | 647 |
| symbols | 328 | 26 |
| types_constants | 252 | 19 |
| mir | 234 | 25 |
| semantic | 120 | 7 |
| ownership | 79 | 7 |

## Compiler profile · compiler

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| load_parse | 32144 | 3438 |
| symbols | 13600 | 1044 |
| types_constants | 7400 | 742 |
| mir | 7029 | 557 |
| semantic | 5285 | 361 |
| ownership | 2457 | 201 |

Baseline measured 2026-12-28T21:51:00.341369+00:00.
