# Two-input loops and sparse memory

[CI run 52423591752](https://github.com/Myrmix456/LarProg/actions/runs/52423591752) tested commit 5468170. Each platform built LarProg with Clang. Compare modes within a row. The three runners use different hardware.

## Sparse buffers

The [memory test](../sparse.larp) writes 16,384 nonzero entries with a stride of 1,024 in a logical array of 16,777,216 i64 values. It reads back each entry and the adjacent zero. The compact table has 32,768 usable slots plus one header, or 524,304 bytes of storage. The dense buffer has 128 MiB of logical data. Both modes use the same executable and validate the same checksum.

Medians of eight launches after warmup include process startup, initialization and cleanup. Memory is process peak RSS on Linux and peak working set on Windows. The OS may leave untouched heap pages uncommitted. The measured savings depend on page policy and access density.

| Platform | Heap MiB | Sparse MiB | Heap ms | Sparse ms |
| --- | ---: | ---: | ---: | ---: |
| Linux x86-64 | 65.293 | 1.793 | 28.497 | 1.175 |
| Linux ARM64 | 128.111 | 1.488 | 6.347 | 1.323 |
| Windows x86-64 | 66.406 | 3.133 | 26.493 | 5.390 |

## Dot product

[The benchmark](../dot.larp) updates one element before each full dot product. The table shows median nanoseconds per input pair over six measured samples after warmup, excluding process startup. Auto is a plain loop at `-O3`. Base adds `--no-vectorize`, which leaves LLVM optimization enabled. The last column calls the checked library function. See [the runner](../sizes.py) for the independent checksum calculation.

At 1,024 pairs, the [first packed implementation on ARM64](https://github.com/Myrmix456/LarProg/actions/runs/52422733255/job/162162456758) took 0.778 ns per pair against 0.216 for its control. With four independent scalar products the final ARM64 run matched its control at 0.299. The x86-64 runs improved at this size. Results vary with input length and CPU. The `sizes-*` artifacts include the raw samples while retained by GitHub.

### [Linux x86-64](https://github.com/Myrmix456/LarProg/actions/runs/52423591752/job/162165429145)

| Pairs | Auto | Base | std.simd::dot |
| ---: | ---: | ---: | ---: |
| 3 | 1.212 | 1.145 | 2.259 |
| 4 | 0.475 | 1.766 | 1.826 |
| 7 | 0.748 | 0.966 | 1.362 |
| 8 | 0.459 | 0.996 | 1.151 |
| 11 | 0.826 | 0.874 | 1.054 |
| 12 | 0.597 | 0.842 | 0.704 |
| 15 | 0.710 | 0.822 | 0.699 |
| 16 | 0.360 | 0.594 | 0.427 |
| 31 | 0.554 | 0.751 | 0.632 |
| 32 | 0.328 | 0.567 | 0.335 |
| 63 | 0.504 | 0.590 | 0.531 |
| 64 | 0.331 | 0.549 | 0.329 |
| 65 | 0.498 | 0.589 | 0.516 |
| 79 | 0.463 | 0.571 | 0.483 |
| 80 | 0.464 | 0.577 | 0.472 |
| 81 | 0.464 | 0.572 | 0.472 |
| 128 | 0.335 | 0.542 | 0.331 |
| 257 | 0.365 | 0.544 | 0.368 |
| 1024 | 0.329 | 0.538 | 0.330 |
| 8192 | 0.357 | 0.539 | 0.354 |
| 131072 | 0.437 | 0.568 | 0.435 |
| 524288 | 0.539 | 0.597 | 0.535 |
| 4194304 | 1.070 | 1.142 | 1.073 |

### [Linux ARM64](https://github.com/Myrmix456/LarProg/actions/runs/52423591752/job/162165429269)

| Pairs | Auto | Base | std.simd::dot |
| ---: | ---: | ---: | ---: |
| 3 | 1.088 | 1.184 | 1.546 |
| 4 | 0.662 | 0.618 | 0.970 |
| 7 | 0.927 | 0.929 | 1.114 |
| 8 | 0.642 | 0.406 | 0.620 |
| 11 | 0.931 | 0.886 | 0.906 |
| 12 | 0.834 | 0.931 | 0.880 |
| 15 | 0.791 | 0.831 | 0.850 |
| 16 | 0.353 | 0.339 | 0.378 |
| 31 | 0.548 | 0.571 | 0.521 |
| 32 | 0.320 | 0.310 | 0.327 |
| 63 | 0.394 | 0.420 | 0.387 |
| 64 | 0.306 | 0.308 | 0.313 |
| 65 | 0.394 | 0.408 | 0.395 |
| 79 | 0.371 | 0.390 | 0.364 |
| 80 | 0.379 | 0.383 | 0.383 |
| 81 | 0.378 | 0.382 | 0.377 |
| 128 | 0.303 | 0.308 | 0.301 |
| 257 | 0.324 | 0.323 | 0.322 |
| 1024 | 0.299 | 0.299 | 0.305 |
| 8192 | 0.336 | 0.338 | 0.338 |
| 131072 | 0.371 | 0.379 | 0.377 |
| 524288 | 0.502 | 0.501 | 0.508 |
| 4194304 | 0.672 | 0.714 | 0.662 |

### [Windows x86-64](https://github.com/Myrmix456/LarProg/actions/runs/52423591752/job/162165429271)

| Pairs | Auto | Base | std.simd::dot |
| ---: | ---: | ---: | ---: |
| 3 | 4.099 | 4.514 | 2.289 |
| 4 | 1.954 | 2.484 | 1.311 |
| 7 | 0.744 | 1.283 | 1.332 |
| 8 | 1.047 | 1.301 | 1.164 |
| 11 | 0.651 | 0.985 | 0.998 |
| 12 | 1.251 | 0.913 | 0.601 |
| 15 | 1.248 | 0.845 | 0.796 |
| 16 | 0.409 | 0.729 | 0.520 |
| 31 | 0.639 | 0.581 | 0.529 |
| 32 | 0.381 | 0.479 | 0.414 |
| 63 | 0.394 | 0.459 | 0.390 |
| 64 | 0.335 | 0.428 | 0.361 |
| 65 | 0.378 | 0.457 | 0.371 |
| 79 | 0.368 | 0.436 | 0.371 |
| 80 | 0.357 | 0.436 | 0.351 |
| 81 | 0.354 | 0.436 | 0.366 |
| 128 | 0.321 | 0.401 | 0.335 |
| 257 | 0.319 | 0.440 | 0.324 |
| 1024 | 0.315 | 0.393 | 0.317 |
| 8192 | 0.345 | 0.411 | 0.345 |
| 131072 | 0.362 | 0.429 | 0.361 |
| 524288 | 0.358 | 0.417 | 0.370 |
| 4194304 | 0.595 | 0.603 | 0.592 |
