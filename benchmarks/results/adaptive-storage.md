# Automatic array storage

[CI run 52530543410](https://github.com/Myrmix456/LarProg/actions/runs/52530543410) measured [1e04b15](https://github.com/Myrmix456/LarProg/commit/1e04b150341a25f645b0e20637a3444e8d250109). Run `python benchmarks/sparse.py build/native/compiler/larc --sweep --runs 6` from the repository root with the self-hosted compiler.

[The workload](../sparse.larp) writes every stride-th element, then reads each written slot and its untouched neighbor. All modes must produce the same checksum. Dense uses a mutable slice, Auto uses direct heap indexing and Explicit sparse reserves twice the number of writes in `std.sparse`. The latter requires knowing a capacity in advance.

Each column reports the median of six runs after warmup, with rotating execution order. Time includes process startup. Peak memory covers the entire process (Linux maximum RSS or Windows peak working set). A dense allocation can occupy less physical memory than its logical size when the workload skips pages. Compare modes within a row. CI hosts and page sizes vary.

## Findings

- For 128 MiB at stride 1024, automatic storage lowered peak memory and elapsed time on every host. The fixed-budget sparse buffer was smaller and faster still.
- At 25% occupancy, automatic storage used less than half the peak memory of dense storage on each platform but took longer. At 50%, the stride prediction selected contiguous storage up front. Memory converged with the dense baseline, while indexed access through the descriptor still cost time.
- For the 8 MiB workload, the explicit sparse buffer reached roughly the dense memory footprint at 25% and exceeded it at 50%. The measurements cover regular strides only. They do not establish an optimal threshold for arbitrary access patterns.

## [Linux x86-64](https://github.com/Myrmix456/LarProg/actions/runs/52530543410/job/162522563778)

| Logical MiB | Stride | Nonzero % | Dense MiB | Auto MiB | Explicit sparse MiB | Dense ms | Auto ms | Explicit sparse ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | 1024 | 0.098 | 65.543 | 3.168 | 1.918 | 20.651 | 1.604 | 0.964 |
| 8 | 1024 | 0.098 | 5.543 | 1.793 | 1.793 | 1.582 | 0.562 | 0.532 |
| 8 | 256 | 0.391 | 9.543 | 2.043 | 1.793 | 2.690 | 0.701 | 0.618 |
| 8 | 64 | 1.563 | 9.543 | 2.043 | 1.918 | 2.549 | 0.925 | 0.905 |
| 8 | 16 | 6.25 | 9.543 | 2.418 | 3.418 | 2.624 | 1.751 | 2.331 |
| 8 | 8 | 12.5 | 9.543 | 2.668 | 5.418 | 2.780 | 2.801 | 4.487 |
| 8 | 4 | 25 | 9.543 | 3.918 | 9.418 | 2.793 | 5.067 | 9.165 |
| 8 | 2 | 50 | 9.543 | 9.293 | 17.418 | 2.917 | 3.932 | 20.240 |

## [Linux ARM64](https://github.com/Myrmix456/LarProg/actions/runs/52530543410/job/162522563820)

| Logical MiB | Stride | Nonzero % | Dense MiB | Auto MiB | Explicit sparse MiB | Dense ms | Auto ms | Explicit sparse ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | 1024 | 0.098 | 128.285 | 2.742 | 1.492 | 4.717 | 1.995 | 1.171 |
| 8 | 1024 | 0.098 | 8.311 | 1.367 | 1.236 | 1.262 | 0.774 | 0.742 |
| 8 | 256 | 0.391 | 9.271 | 1.492 | 1.367 | 1.632 | 0.975 | 0.826 |
| 8 | 64 | 1.563 | 9.328 | 1.617 | 1.492 | 1.767 | 1.221 | 1.174 |
| 8 | 16 | 6.25 | 9.301 | 1.992 | 2.992 | 1.903 | 2.228 | 2.970 |
| 8 | 8 | 12.5 | 9.273 | 2.242 | 4.992 | 2.095 | 3.548 | 5.433 |
| 8 | 4 | 25 | 9.332 | 3.492 | 9.148 | 2.168 | 5.929 | 10.072 |
| 8 | 2 | 50 | 9.303 | 9.148 | 17.199 | 2.493 | 3.767 | 28.820 |

## [Windows x86-64](https://github.com/Myrmix456/LarProg/actions/runs/52530543410/job/162522563722)

| Logical MiB | Stride | Nonzero % | Dense MiB | Auto MiB | Explicit sparse MiB | Dense ms | Auto ms | Explicit sparse ms |
|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 128 | 1024 | 0.098 | 66.398 | 3.973 | 3.117 | 34.597 | 7.514 | 5.973 |
| 8 | 1024 | 0.098 | 6.398 | 2.766 | 2.777 | 7.043 | 5.383 | 5.241 |
| 8 | 256 | 0.391 | 10.398 | 2.779 | 2.742 | 7.317 | 5.669 | 5.453 |
| 8 | 64 | 1.563 | 10.398 | 2.801 | 3.117 | 7.739 | 6.289 | 5.891 |
| 8 | 16 | 6.25 | 10.398 | 3.133 | 4.395 | 8.289 | 7.813 | 7.502 |
| 8 | 8 | 12.5 | 10.402 | 3.777 | 6.395 | 8.717 | 9.720 | 10.688 |
| 8 | 4 | 25 | 10.402 | 4.723 | 10.395 | 9.220 | 13.666 | 18.169 |
| 8 | 2 | 50 | 10.402 | 10.395 | 18.395 | 9.296 | 12.759 | 35.827 |
