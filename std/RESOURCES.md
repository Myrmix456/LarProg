# Hosted runtime budgets

Use `std.resources` for snapshots. Set environment variables before starting
the process. Configuration is cached on first use.

| Setting | Range | Default |
|---|---|---|
| `LARPROG_WORKERS` | 1–256 | CPUs in the process affinity mask on Windows or Linux, clamped to 4–32, otherwise 4 |
| `LARPROG_IO_WORKERS` | 1–4 | 4 |
| `LARPROG_MAX_THREADS` | 1–260 | compute limit plus 4 |
| `LARPROG_MEMORY_BYTES` | 0–9223372036854775807 | 0 (unbounded) |

Thread settings require decimal digits without leading zeros. Invalid
settings select the default. `workers()` counts reserved and running
pool threads. `limit()` reports the shared cap. The main thread, dedicated
threads and external libraries are outside this cap. Pools grow on demand.
One slot stays available for the first compute worker. With no available
I/O worker, [unbounded waits](AIO.md) can perform queued operations.
For a small machine try two compute workers and three total slots. Allow
enough workers for all simultaneous blocking dependencies.

`memory_used()` counts outstanding heap reservations including allocation
headers. `memory_peak()` is the high-water mark including pending allocations.
Growing a block reserves space for both copies. `memory_limit()` reports
the hard byte limit. A malformed nonempty value exits with status 2.
The counters cover runtime-managed heap buffers, arenas, pools, text
regions, task records and I/O buffers. They exclude stacks, static storage,
OS and CRT overhead, platform path conversion helpers, foreign libraries,
device memory and other processes such as the linker. Measure whole-build
memory separately with [windows_build.py](../benchmarks/windows_build.py).

`pressure()` compares live reservations to the smaller of half the available
physical memory at initial sampling (where supported) and the configured
ceiling less one eighth. Optional local buffers can be released under
pressure. Failed optional index growth preserves existing handles. A
failed task or group allocation returns an error. Release unneeded handles
before retrying. Mandatory allocations such as `heap` and text creation
still exit with status 2 on exhaustion. The limit cannot guarantee recovery
from system-wide memory exhaustion.

[Integration tests](../tests/integration/resources.py) exercise these settings
with both compilers. See also [cooperative execution](ASYNC.md).
