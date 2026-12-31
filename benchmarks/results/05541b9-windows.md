# LarProg benchmark report

2026-12-30T20:52:04.346016+00:00 · Windows-11-10.0.26300-SP0 · Intel64 Family 6 Model 141 Stepping 1, GenuineIntel

LP larc 0.5.0 · Rust rustc 1.99.1 (58cf8f9c3 2026-10-13) · go version go1.26.5 windows/amd64 · Zig 0.17.1 · goose v2026.6 (runtime 7dae532b125a) · backend 0.17.1

Warmups 1 · samples 12 · standard inputs

## Build measurements

One build per language, with existing caches.

| Language | Build (ms) | Binary (bytes) |
| --- | ---: | ---: |
| LP | 800.89 | 242688 |
| Rust | 2050.23 | 174080 |
| Go | 20616.95 | 2607616 |
| Goose | 2432.18 | 235008 |

Rebuilds after initial build · 4 fresh output directories per language

| Language | Median (ms) | MAD (ms) |
| --- | ---: | ---: |
| LP | 775.01 | 49.51 |
| Rust | 1041.96 | 129.37 |
| Go | 1267.54 | 77.72 |
| Goose | 1976.61 | 269.82 |

## Wall time including startup (ms)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 11.848 ± 1.373 | 13.076 ± 1.801 | 16.225 ± 1.988 | 13.307 ± 0.905 |
| fib | 11.040 ± 0.692 | 182.420 ± 19.979 | 324.114 ± 25.933 | 191.622 ± 19.684 |
| math | 78.033 ± 3.973 | 122.253 ± 6.621 | 146.738 ± 14.352 | 117.282 ± 7.373 |
| sort | 25.841 ± 2.956 | 63.975 ± 4.260 | 56.667 ± 3.109 | 65.939 ± 9.143 |
| array | 20.077 ± 1.520 | 31.340 ± 3.122 | 32.863 ± 3.782 | 24.036 ± 2.076 |
| large | 98.563 ± 1.856 | 128.605 ± 8.512 | 131.186 ± 4.184 | 142.933 ± 3.194 |
| text | 18.229 ± 0.981 | 27.739 ± 1.691 | 29.720 ± 2.825 | 26.924 ± 2.803 |
| alloc | 29.427 ± 2.399 | 99.931 ± 4.442 | 144.566 ± 3.234 | 80.460 ± 3.488 |
| threads | 68.465 ± 3.809 | 117.880 ± 10.417 | 133.242 ± 9.615 | 109.370 ± 7.612 |
| text-long | 55.991 ± 5.680 | 143.391 ± 11.174 | 136.331 ± 10.900 | 142.485 ± 7.700 |
| map | 16.585 ± 0.516 | 36.485 ± 3.621 | 70.883 ± 7.342 | 35.254 ± 3.185 |
| reduce | 18.485 ± 2.100 | 36.671 ± 3.236 | 69.764 ± 5.826 | 29.596 ± 3.049 |

Geometric mean LP / Rust excluding startup · 0.423×. Lower values favor LP.

Geometric mean LP / Go excluding startup · 0.336×. Lower values favor LP.

Geometric mean LP / Goose excluding startup · 0.450×. Lower values favor LP.

## Process CPU time (ms)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 15.625 ± 0.000 | 7.812 ± 7.812 | 7.812 ± 7.812 | 0.000 ± 0.000 |
| fib | 15.625 ± 0.000 | 171.875 ± 15.625 | 312.500 ± 15.625 | 171.875 ± 15.625 |
| math | 78.125 ± 0.000 | 125.000 ± 0.000 | 140.625 ± 15.625 | 117.188 ± 7.812 |
| sort | 15.625 ± 0.000 | 62.500 ± 0.000 | 46.875 ± 0.000 | 54.688 ± 7.812 |
| array | 15.625 ± 0.000 | 23.438 ± 7.812 | 15.625 ± 0.000 | 15.625 ± 0.000 |
| large | 93.750 ± 0.000 | 125.000 ± 15.625 | 125.000 ± 7.812 | 140.625 ± 0.000 |
| text | 15.625 ± 0.000 | 15.625 ± 0.000 | 31.250 ± 0.000 | 31.250 ± 7.812 |
| alloc | 31.250 ± 0.000 | 93.750 ± 0.000 | 203.125 ± 54.688 | 70.312 ± 7.812 |
| threads | 109.375 ± 7.812 | 218.750 ± 15.625 | 242.188 ± 15.625 | 187.500 ± 15.625 |
| text-long | 62.500 ± 0.000 | 140.625 ± 15.625 | 125.000 ± 0.000 | 140.625 ± 0.000 |
| map | 15.625 ± 0.000 | 31.250 ± 0.000 | 62.500 ± 15.625 | 31.250 ± 7.812 |
| reduce | 15.625 ± 0.000 | 31.250 ± 0.000 | 62.500 ± 0.000 | 15.625 ± 0.000 |

## Peak memory (MiB)

Median ± MAD

| Case | LP | Rust | Go | Goose |
| --- | ---: | ---: | ---: | ---: |
| startup | 4.078 ± 0.000 | 4.193 ± 0.002 | 5.711 ± 0.010 | 4.043 ± 0.004 |
| fib | 4.076 ± 0.002 | 4.193 ± 0.002 | 5.771 ± 0.049 | 4.047 ± 0.000 |
| math | 4.078 ± 0.000 | 4.191 ± 0.004 | 5.742 ± 0.004 | 4.045 ± 0.002 |
| sort | 4.070 ± 0.000 | 4.176 ± 0.004 | 5.887 ± 0.023 | 4.172 ± 0.000 |
| array | 7.596 ± 0.002 | 7.707 ± 0.000 | 10.838 ± 0.068 | 8.105 ± 0.002 |
| large | 35.596 ± 0.002 | 35.709 ± 0.006 | 38.840 ± 0.027 | 36.105 ± 0.002 |
| text | 4.076 ± 0.002 | 4.195 ± 0.004 | 5.787 ± 0.039 | 4.051 ± 0.000 |
| alloc | 4.078 ± 0.000 | 4.287 ± 0.002 | 13.127 ± 1.389 | 4.051 ± 0.000 |
| threads | 4.113 ± 0.000 | 4.244 ± 0.002 | 5.816 ± 0.045 | 4.059 ± 0.000 |
| text-long | 4.074 ± 0.002 | 4.195 ± 0.004 | 5.750 ± 0.014 | 4.051 ± 0.000 |
| map | 7.598 ± 0.000 | 7.711 ± 0.004 | 10.832 ± 0.035 | 8.109 ± 0.002 |
| reduce | 7.594 ± 0.000 | 7.715 ± 0.004 | 10.799 ± 0.016 | 8.109 ± 0.000 |

Geometric mean LP / Rust excluding startup · 0.976×. Lower values favor LP.

Geometric mean LP / Go excluding startup · 0.669×. Lower values favor LP.

Geometric mean LP / Goose excluding startup · 0.983×. Lower values favor LP.

## Compiler profile · suite

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| native_backend | 916000 | 14931.5 |
| llvm_ir | 16990 | 1947.5 |
| load_parse | 4379 | 833 |
| types_constants | 1060.5 | 232.5 |
| mir | 752 | 181 |
| symbols | 746.5 | 169 |
| semantic | 525.5 | 83 |
| ownership | 394 | 76.5 |
| read_ir | 2 | 0 |

## Compiler profile · compiler

| Phase | Median (µs) | MAD (µs) |
| --- | ---: | ---: |
| load_parse | 86398.5 | 3728.5 |
| types_constants | 18906 | 389 |
| symbols | 18838.5 | 814.5 |
| mir | 18285.5 | 1305 |
| semantic | 14481 | 830 |
| ownership | 9023 | 705.5 |
