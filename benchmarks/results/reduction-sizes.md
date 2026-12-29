# Reduction time by input size

[Run 52421126946](https://github.com/Myrmix456/LarProg/actions/runs/52421126946) tested commit 6bd3b00 with native Clang backends. Times are median nanoseconds per element over six measured samples after one warmup. Each pass also updates one element before summing. The timed interval excludes compilation, startup and initial allocation. The [runner](../sizes.py) checks every checksum.

Auto and base use the same LarProg reduction at `-O3`. Base adds `--no-vectorize`, leaving LLVM optimization enabled. The last column uses `std.simd::sum`. Compare columns within a row. At 1,024 elements auto was faster on all three runners. At 4,194,304 elements it was slightly slower on Linux x86-64. These are measurements of the whole reduction loop, including the per-pass update.

## ARM64 strided scan

[On the same ARM64 runner](https://github.com/Myrmix456/LarProg/actions/runs/52421126946/job/162157075982), a separate 32-sample end-to-end benchmark measured 32 MiB strided access including process startup and initialization. LP-nohint skips the transparent huge page hint. LP-base disables the LarProg automatic loop pass.

| Metric | LP | LP-base | LP-nohint | Rust |
| --- | ---: | ---: | ---: | ---: |
| Wall ms | 14.839 | 14.699 | 36.808 | 38.288 |
| CPU ms | 14.739 | 14.599 | 36.719 | 38.173 |
| Peak MiB | 33.211 | 33.207 | 33.117 | 33.596 |
| Minor faults | 597 | 597 | 8262 | 8273.5 |

The speedup on this workload tracks the page hint. This loop uses a non-unit stride and does not qualify for automatic vectorization.

## [Linux ARM64](https://github.com/Myrmix456/LarProg/actions/runs/52421126946/job/162157075982)

| Elements | Auto | Base | std.simd |
| ---: | ---: | ---: | ---: |
| 3 | 1.120 | 1.080 | 1.490 |
| 4 | 0.974 | 0.974 | 0.640 |
| 7 | 0.759 | 0.818 | 0.732 |
| 8 | 0.564 | 0.568 | 0.382 |
| 11 | 0.612 | 0.559 | 0.519 |
| 12 | 0.364 | 0.505 | 0.401 |
| 15 | 0.430 | 0.515 | 0.432 |
| 16 | 0.301 | 0.446 | 0.265 |
| 31 | 0.301 | 0.360 | 0.276 |
| 32 | 0.192 | 0.275 | 0.174 |
| 63 | 0.187 | 0.232 | 0.174 |
| 64 | 0.125 | 0.208 | 0.126 |
| 65 | 0.149 | 0.231 | 0.142 |
| 79 | 0.142 | 0.217 | 0.135 |
| 80 | 0.126 | 0.207 | 0.125 |
| 81 | 0.132 | 0.218 | 0.127 |
| 128 | 0.108 | 0.176 | 0.108 |
| 257 | 0.097 | 0.162 | 0.094 |
| 1024 | 0.079 | 0.155 | 0.079 |
| 8192 | 0.079 | 0.148 | 0.080 |
| 131072 | 0.155 | 0.177 | 0.157 |
| 524288 | 0.164 | 0.175 | 0.177 |
| 4194304 | 0.189 | 0.193 | 0.193 |

## [Linux x86-64](https://github.com/Myrmix456/LarProg/actions/runs/52421126946/job/162157076188)

| Elements | Auto | Base | std.simd |
| ---: | ---: | ---: | ---: |
| 3 | 2.685 | 4.344 | 1.373 |
| 4 | 1.282 | 1.965 | 2.197 |
| 7 | 0.950 | 1.531 | 1.089 |
| 8 | 0.804 | 1.013 | 1.127 |
| 11 | 1.054 | 0.837 | 0.746 |
| 12 | 0.791 | 0.684 | 0.787 |
| 15 | 0.600 | 0.633 | 0.610 |
| 16 | 0.606 | 0.521 | 0.584 |
| 31 | 0.433 | 0.363 | 0.396 |
| 32 | 0.325 | 0.279 | 0.312 |
| 63 | 0.253 | 0.265 | 0.223 |
| 64 | 0.168 | 0.158 | 0.166 |
| 65 | 0.219 | 0.210 | 0.182 |
| 79 | 0.174 | 0.212 | 0.162 |
| 80 | 0.162 | 0.185 | 0.145 |
| 81 | 0.171 | 0.193 | 0.145 |
| 128 | 0.094 | 0.108 | 0.096 |
| 257 | 0.091 | 0.097 | 0.090 |
| 1024 | 0.080 | 0.084 | 0.081 |
| 8192 | 0.093 | 0.086 | 0.087 |
| 131072 | 0.179 | 0.183 | 0.178 |
| 524288 | 0.175 | 0.193 | 0.193 |
| 4194304 | 0.350 | 0.337 | 0.338 |

## [Windows x86-64](https://github.com/Myrmix456/LarProg/actions/runs/52421126946/job/162157076227)

| Elements | Auto | Base | std.simd |
| ---: | ---: | ---: | ---: |
| 3 | 0.643 | 0.567 | 0.942 |
| 4 | 0.597 | 1.357 | 1.597 |
| 7 | 0.872 | 0.829 | 0.645 |
| 8 | 0.690 | 0.677 | 0.792 |
| 11 | 0.581 | 0.586 | 0.508 |
| 12 | 0.596 | 0.508 | 0.551 |
| 15 | 0.432 | 0.466 | 0.429 |
| 16 | 0.491 | 0.427 | 0.432 |
| 31 | 0.340 | 0.383 | 0.501 |
| 32 | 0.246 | 0.244 | 0.245 |
| 63 | 0.165 | 0.281 | 0.191 |
| 64 | 0.141 | 0.172 | 0.138 |
| 65 | 0.154 | 0.213 | 0.142 |
| 79 | 0.131 | 0.197 | 0.124 |
| 80 | 0.126 | 0.178 | 0.123 |
| 81 | 0.135 | 0.183 | 0.121 |
| 128 | 0.078 | 0.142 | 0.080 |
| 257 | 0.062 | 0.134 | 0.062 |
| 1024 | 0.058 | 0.118 | 0.059 |
| 8192 | 0.059 | 0.116 | 0.059 |
| 131072 | 0.067 | 0.118 | 0.067 |
| 524288 | 0.079 | 0.121 | 0.073 |
| 4194304 | 0.164 | 0.185 | 0.168 |
