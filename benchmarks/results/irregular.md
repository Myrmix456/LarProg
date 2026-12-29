# Irregular array updates

[Paired CI run](https://github.com/Myrmix456/LarProg/actions/runs/52534428969) compared the memory runtime from [b1d5de9](https://github.com/Myrmix456/LarProg/commit/b1d5de97f264be4a6b88cb7ae9770f91e0dab769) with [1551bd8](https://github.com/Myrmix456/LarProg/commit/1551bd8). The same compiler built both programs with `-O3`. Only the linked memory object differed. Each host alternated the two executables for 12 measured rounds after warmup. The table shows medians including process startup. Peak memory is process RSS on Linux and peak working set on Windows.

| Platform | Pattern | Before ms | After ms | Time saved | Before MiB | After MiB |
|---|---|---:|---:|---:|---:|---:|
| [Linux x64](https://github.com/Myrmix456/LarProg/actions/runs/52534428969/job/162535912152) | scattered | 39.238 | 29.833 | 24.0% | 3.547 | 3.543 |
| [Linux x64](https://github.com/Myrmix456/LarProg/actions/runs/52534428969/job/162535912152) | mixed | 27.614 | 20.549 | 25.6% | 2.797 | 2.793 |
| [Linux ARM64](https://github.com/Myrmix456/LarProg/actions/runs/52534428969/job/162535912227) | scattered | 48.536 | 45.207 | 6.9% | 2.992 | 2.992 |
| [Linux ARM64](https://github.com/Myrmix456/LarProg/actions/runs/52534428969/job/162535912227) | mixed | 34.288 | 31.806 | 7.2% | 2.367 | 2.367 |
| [Windows x64](https://github.com/Myrmix456/LarProg/actions/runs/52534428969/job/162535911847) | scattered | 42.605 | 33.728 | 20.8% | 4.887 | 4.883 |
| [Windows x64](https://github.com/Myrmix456/LarProg/actions/runs/52534428969/job/162535911847) | mixed | 31.153 | 24.109 | 22.6% | 4.297 | 4.293 |

The 40-byte tile header now holds prefix counts for the four bitmap words. Looking up a packed position needs one population count. Clearing an absent entry skips that calculation. The results show little difference in peak memory. Inserting or removing a value can still move a suffix of the packed array.

## Reproduction

Run from the repository root with two self-hosted compiler installations, each with its own runtime objects.

```sh
python benchmarks/sparse.py build/current/compiler/larc --baseline build/before/compiler/larc --irregular --runs 12 --output build/paired.json
```

[The benchmark](../sparse.larp) replays 131,072 pseudo-random keys eight times in an 8 MiB logical array. Each step reads the previous value, writes a value or clears it, then reads the adjacent slot. Mixed mode directs every second write to the first 32,768 positions. The [Python runner](../sparse.py) checks each checksum against an independent list implementation. The baseline option applies only to these two workloads.

Separate [before](https://github.com/Myrmix456/LarProg/actions/runs/52532499832) and [after](https://github.com/Myrmix456/LarProg/actions/runs/52533147269) jobs ran on different CI allocations. They suggested a slowdown on ARM64 that did not reproduce in the paired run. Compare versions within each host. These two fixed traces cannot predict performance for every access pattern.
