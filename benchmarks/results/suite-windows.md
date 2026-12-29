# LarProg benchmark report

2026-12-29T14:13:56.863200+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Rust rustc 1.99.1 (58cf8f9c3 2026-10-13) · go version go1.26.5 windows/amd64 · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 20 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 480.38 | 239104 |
| Rust | 518.24 | 174080 |
| Go | 744.49 | 2607616 |
| Goose | 898.18 | 235008 |

Rebuilds after initial build · 8 fresh output directories per language

| Language | Median (ms) | MAD (ms) |
| --- | ---: | ---: |
| LP | 446.94 | 13.25 |
| Rust | 607.93 | 20.97 |
| Go | 746.79 | 52.68 |
| Goose | 1059.07 | 26.89 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 8.607 ± 0.646 | 8.752 ± 0.459 | 11.076 ± 0.855 | 8.518 ± 0.559 |
| fib | 7.154 ± 0.477 | 111.002 ± 6.516 | 202.443 ± 13.915 | 123.067 ± 6.687 |
| math | 48.545 ± 3.799 | 79.132 ± 3.523 | 86.451 ± 2.970 | 70.587 ± 2.764 |
| sort | 20.122 ± 1.710 | 35.855 ± 2.090 | 28.873 ± 2.107 | 30.312 ± 1.997 |
| array | 10.858 ± 0.610 | 12.646 ± 0.773 | 15.259 ± 0.998 | 11.444 ± 0.709 |
| large | 54.840 ± 3.909 | 70.937 ± 5.114 | 74.582 ± 2.684 | 84.210 ± 3.325 |
| text | 10.134 ± 1.226 | 15.361 ± 2.187 | 17.844 ± 2.029 | 15.709 ± 1.811 |
| alloc | 13.382 ± 0.648 | 50.708 ± 2.043 | 81.716 ± 4.574 | 39.145 ± 2.681 |
| threads | 32.250 ± 1.043 | 50.257 ± 1.200 | 58.868 ± 2.843 | 49.687 ± 2.325 |
| text-long | 28.478 ± 3.085 | 73.271 ± 5.945 | 69.649 ± 4.858 | 80.227 ± 8.692 |
| map | 8.991 ± 1.070 | 17.526 ± 1.822 | 31.960 ± 2.776 | 16.239 ± 1.369 |
| reduce | 9.585 ± 0.840 | 18.812 ± 2.205 | 35.332 ± 2.636 | 16.231 ± 0.930 |

Geometric mean LP / Rust excluding startup · 0.454×. Lower values favor LP.

Geometric mean LP / Go excluding startup · 0.356×. Lower values favor LP.

Geometric mean LP / Goose excluding startup · 0.474×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 0.000 ± 0.000 | 7.812 ± 7.812 | 0.000 ± 0.000 | 0.000 ± 0.000 |
| fib | 0.000 ± 0.000 | 109.375 ± 7.812 | 187.500 ± 15.625 | 109.375 ± 7.812 |
| math | 46.875 ± 0.000 | 78.125 ± 7.812 | 93.750 ± 0.000 | 62.500 ± 0.000 |
| sort | 15.625 ± 0.000 | 31.250 ± 0.000 | 31.250 ± 0.000 | 31.250 ± 0.000 |
| array | 7.812 ± 7.812 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| large | 46.875 ± 0.000 | 62.500 ± 0.000 | 62.500 ± 0.000 | 78.125 ± 0.000 |
| text | 0.000 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| alloc | 15.625 ± 0.000 | 46.875 ± 0.000 | 109.375 ± 15.625 | 31.250 ± 0.000 |
| threads | 62.500 ± 7.812 | 93.750 ± 0.000 | 109.375 ± 15.625 | 93.750 ± 0.000 |
| text-long | 31.250 ± 0.000 | 62.500 ± 7.812 | 62.500 ± 0.000 | 78.125 ± 0.000 |
| map | 0.000 ± 0.000 | 15.625 ± 0.000 | 31.250 ± 0.000 | 15.625 ± 0.000 |
| reduce | 0.000 ± 0.000 | 15.625 ± 0.000 | 31.250 ± 0.000 | 15.625 ± 0.000 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 4.074 ± 0.000 | 4.195 ± 0.004 | 5.713 ± 0.008 | 4.051 ± 0.000 |
| fib | 4.074 ± 0.000 | 4.195 ± 0.004 | 5.824 ± 0.055 | 4.051 ± 0.000 |
| math | 4.074 ± 0.000 | 4.199 ± 0.004 | 5.756 ± 0.021 | 4.051 ± 0.000 |
| sort | 4.186 ± 0.002 | 4.184 ± 0.004 | 5.902 ± 0.043 | 4.172 ± 0.000 |
| array | 7.598 ± 0.002 | 7.721 ± 0.006 | 10.799 ± 0.029 | 8.113 ± 0.000 |
| large | 35.598 ± 0.004 | 35.719 ± 0.004 | 38.887 ± 0.059 | 36.109 ± 0.000 |
| text | 4.070 ± 0.002 | 4.199 ± 0.000 | 5.719 ± 0.004 | 4.055 ± 0.000 |
| alloc | 4.078 ± 0.000 | 4.291 ± 0.002 | 20.297 ± 8.406 | 4.053 ± 0.002 |
| threads | 4.104 ± 0.002 | 4.250 ± 0.000 | 5.809 ± 0.043 | 4.070 ± 0.002 |
| text-long | 4.070 ± 0.004 | 4.197 ± 0.002 | 5.740 ± 0.006 | 4.055 ± 0.000 |
| map | 7.598 ± 0.004 | 7.723 ± 0.004 | 10.824 ± 0.043 | 8.113 ± 0.000 |
| reduce | 7.598 ± 0.000 | 7.723 ± 0.004 | 10.791 ± 0.016 | 8.113 ± 0.000 |

Geometric mean LP / Rust excluding startup · 0.977×. Lower values favor LP.

Geometric mean LP / Go excluding startup · 0.645×. Lower values favor LP.

Geometric mean LP / Goose excluding startup · 0.984×. Lower values favor LP.

## Compiler profile · suite

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| native_backend | 505685 | 21717 |
| llvm_ir | 5663.5 | 522 |
| load_parse | 4061.5 | 437.5 |
| types_constants | 378.5 | 24 |
| symbols | 358.5 | 22 |
| mir | 315 | 26 |
| semantic | 184 | 15.5 |
| ownership | 115 | 10 |
| read_ir | 1 | 0 |

## Compiler profile · compiler

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| load_parse | 13942.5 | 965.5 |
| mir | 8208 | 663 |
| types_constants | 8167 | 616.5 |
| symbols | 8105.5 | 549 |
| semantic | 5071.5 | 396.5 |
| ownership | 2691.5 | 327 |
