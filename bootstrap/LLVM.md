# LLVM generation in LarProg

The [bootstrap entry point](check.larp) reads a root source file, loads imports, checks the graph and writes one LLVM module to standard output. Use `--llvm` for LLVM IR, `--mir` for [MIR](MIR.md) or `--symbols` for the symbol table. The modes are mutually exclusive. A failed validation writes a diagnostic instead of a module. Check the exit status before invoking a linker.

## Driver integration

CMake uses the C17 seed to compile the stage 1 [driver](larc.larp) and [checker](check.larp). It compiles the native runtime and [process adapter](../compiler/src/driver/host.c) to objects in `compiler/stages/<configuration>/support`. The stage 1 pair builds stage 2 from the same LarProg sources and these objects. CMake puts the resulting `larc` and `larc-check` side by side. Windows adds the `.exe` suffix.

The driver uses its sibling for `fmt`, `check`, `build` and `run`. It passes the source path and configured standard library directory as separate arguments. The first LLVM comment carries the runtime mode and optional standard modules. The driver reads that comment to select thread, synchronization and network support. Only the driver chooses linker inputs. An unsuccessful invocation stops before linking or publishing output files.

Use `--compiler=c` to compare against the C implementation or `--compiler=larprog` to explicitly request the default. For `check` the driver forwards `--diagnostics` and the selected validation mode directly to stage 2, without creating an IR file. For `fmt` it passes `--fmt --diagnostics` to stage 2. The [formatter](formatter.larp) writes the entry file to stdout after parsing the module graph. Parse errors go to stderr.

The host adapter reads up to 64 bytes from the still-open capture file, including the first line terminator. It exposes the ASCII header length and substring offsets to the driver. This avoids opening the file again, creating an in-memory copy of the entire IR and decoding it as UTF-8. The `read_ir` profile phase now measures the driver's header checks. Capture includes the actual header read.

## Optimized scalar computations

The self-hosted optimizer runs these passes at `-O2` and `-O3`. Use `--no-vectorize` to disable the optimization group, including bounded memoization, for comparisons.

### Branching recursion

[Memoization](memo.larp) applies to hosted internal tasks with a single i64 argument and i64 result. The pass requires at least two calls to the same task within one basic block. Each argument must be the original parameter minus a constant from 1 to 31. The accepted body contains only scalar reads, constants, binary operations, branches, returns and direct self calls. Other calls, input, output, mutation and pointer access disqualify the task.

Each root call owns 32 entries on its stack (544 bytes). The low five bits select an entry. The full signed argument must match before a result can be reused. Results become visible only after a successful return. Collisions evict entries, so the pass cannot guarantee linear time for arbitrary recurrences. Independent calls and threads share no cache.

### Cyclic text and modular fills

The [loop optimizer](autovec.larp) handles the recurrence `x <- (x * k + s[i % len(s)]) % d` over immutable ASCII input. A zero-based unit-stride loop can read four bytes at once when the nonempty string length is divisible by four. For constant `1 <= k <= 255`, `2 <= d <= 2147483647` and an initial value in `[0, d)`, all four unreduced steps fit signed i64. One remainder then gives the same answer. The scalar loop handles the tail, Unicode, empty strings, negative seeds and other failed guards.

For `a[i] <- (base + i) % d` with a positive constant divisor greater than one, a guarded SIMD prefix computes the base remainder once. The entire prefix must stay within one period without signed overflow. Bounds checks and the scalar fallback remain in place.

## CPU vectors and circular indexing

For `sum4`, `add4` and ordinary reductions whose vectorized core is a single indexed load, the emitter dispatches full prefixes of at least 64 elements to a 16-element loop. Each iteration issues four independent four-lane loads. Sums merge four wrapping accumulators in a tree. Updates write each block once. The bulk count is `(full - 4) & -16`, leaving one to four whole vectors for the shared epilogue. Its start is relative to the original lower bound. Scalar cleanup still sees the original vector end. Affine sweep folding and expressions that depend on the index keep their original four-lane path.

The checker identifies [std.simd](../std/simd.larp) by path. The [vector emitter](vectors.larp) checks the module scope and signatures of three internal kernels. It lowers full blocks of four elements to LLVM vector operations. The C seed runs the scalar LarProg bodies. Changes to the kernel contracts must update both implementations. Public wrappers validate arguments and handle the final zero to three elements. A slice only needs the alignment of one i64, including a view starting at an odd offset.

The cycle generator keeps four residues in 32-bit lanes. With a modulus of at most 2³¹ − 1, the difference between the next value and the modulus fits a signed lane even if the addition wrapped across the sign bit. The emitter widens each result to i64 before storing. The x86-64 backend can split wider vectors into SSE2 instructions. This path requires no GPU or additional worker threads.

For dynamic remainder, the backend checks division faults first. A nonnegative dividend and a power-of-two divisor permit masking. All other cases use signed remainder. The sign-bit-only divisor represents the minimum i64, for which masking a nonnegative dividend also gives the correct result.

## Adaptive heap storage

[Storage selection](storage.larp) runs per specialized function. Only a direct binding of a zero-initialized i64 heap is eligible. The pass checks every use before emitting the allocation. A move, a borrowed view, a slice or any unrecognized use disqualifies the entire binding. A direct write indexed by a variable with a recognized unit increment or decrement keeps a contiguous buffer for SIMD. For a zero-based fill immediately after allocation, the emitter can forward an integer stride parameter to the runtime. Strides one and two select contiguous storage up front. This prediction is conservative and does not change the original loop.

An eligible owner keeps the internal pair of pointer and length. The pointer refers to a private descriptor. Bounds checks still run before evaluating the right-hand side of a store. Reads and writes use runtime accessors, so a change of representation cannot invalidate a pending store. The vector pass rejects raw accesses to these descriptors. Release follows the same ownership edges as the ordinary heap and uses a dedicated destructor.

[The runtime](../std/mem.c) keeps one directory pointer per 65,536 positions plus lazily allocated groups of 256 tiles. A sparse tile maps a 256-bit occupancy mask to ordered packed values by counting the set bits preceding the index. Sparse capacity grows geometrically. At 128 nonzeros the tile becomes dense and at 48 it is packed again. A zero write to a missing tile allocates nothing. Empty tiles and groups are freed. Directory size still scales with logical length. For extremely large logical lengths with a known entry budget, consider `std.sparse`.

Each sparse tile caches four byte-sized prefix counts in its 40-byte header. Byte w holds the number of entries before bitmap word w. A lookup needs one population count within that word. An insertion or removal updates all later counts with one integer addition or subtraction. The sparse occupancy limit of 128 prevents carries between bytes. Dense tiles ignore the counts. Demotion reconstructs them alongside the bitmap.

## Loop buffers and arithmetic

When a function allocates a heap buffer inside a loop, its entry block initializes a two-pointer cache. The [runtime](../std/mem.c) reserves up to 4096 bytes on demand for the entire call. Each request initializes the visible elements. A second live buffer, an empty request or a larger request uses the regular allocator. Each recursive invocation and worker has its own cache. Releasing a cached owner makes the block reusable, and each normal return frees the backing allocation. Arenas and user-defined pool policies keep their own lifetimes.

For a positive constant divisor `d` between 2 and 2147483647, LLVM generation can use one conditional subtraction for dividends in `[0, 2*d)`. When `d = 2^k - 1`, the generator folds the high bits into the low k bits first for dividends in `[0, d*(d+1))`. The sum is below `2*d`. Negative and out-of-range values retain signed remainder semantics. LLVM handles powers of two directly.

## Rebuilding the compiler

After [building larc](../README.md#getting-started), run the following from the repository root with fresh output directories. Each pair invokes its own checker to produce LLVM IR for both sources. Zig or Clang consumes the IR and links the existing host objects. No C sources, CMake invocation or seed executable are required during `selfhost`. CMake writes absolute paths for the source root, support directory and tools to `larc.paths` beside the driver. Each `selfhost` invocation propagates that configuration to its output directory. The native adapter ignores configuration files in the caller’s working directory. A change to native code or its ABI requires a new initial build.

### PowerShell 7

```powershell
.\build\local\compiler\larc.exe selfhost build\third --emit-ir
if ($LASTEXITCODE) { throw "Stage 3 failed" }
.\build\third\larc.exe selfhost build\fourth --emit-ir
if ($LASTEXITCODE) { throw "Stage 4 failed" }
foreach ($name in "larc.ll", "larc-check.ll") {
    if ((Get-FileHash "build/third/$name").Hash -ne (Get-FileHash "build/fourth/$name").Hash) {
        throw "Different LLVM IR for $name"
    }
}
```

### Bash

```bash
set -e
./build/native/compiler/larc selfhost build/third --emit-ir
./build/third/larc selfhost build/fourth --emit-ir
cmp build/third/larc.ll build/fourth/larc.ll
cmp build/third/larc-check.ll build/fourth/larc-check.ll
```

The [self-hosting test](../tests/integration/selfhost.py) compares both executables and both IR files byte for byte. The commands above compare just the IR. Use the [Stage 4 target](../README.md#stage-4-verification) for the complete check.

The driver requests stripped self-builds with Zig. With Clang it uses LLD on Windows to suppress PE timestamps and debug records, and disables linker build IDs on Linux. These flags apply only to `selfhost`. The verifier never edits binaries or skips byte ranges. Each verification uses one host and toolchain. It creates a second source tree under the system temporary directory and rebuilds the seed and native objects from scratch. Both trees produce Stage 3 and Stage 4. The verifier requires identical binaries and IR across all four pairs, and checks that each driver uses its own tree’s configuration.

The [Stage 4 runner](../tests/integration/stage4.py) reads the argument lists registered with CTest. It substitutes each generated driver in turn. The two native unit suites run their original reference executables. The runner compares suite exit codes and raw output streams, excluding CTest timing and progress messages. Matching failures still fail verification. The verifier excludes itself from replay to avoid recursion.

The [integration test](../tests/integration/llvm.py) also uses stage 2 to compile and run programs, including nested generic calls, error propagation, Unicode text, custom allocators, threads and loopback TCP.

## How the passes fit together

1. [constants.larp](constants.larp) follows forward references and rejects cycles. It evaluates scalar constant expressions with wrapping signed 64-bit arithmetic, checked division and remainder, boolean operations, comparisons, UTF-8 concatenation, `len` and `bytes`. Decoded literals and concatenations use separate regions. Concatenations have a combined budget of 1 MiB plus one byte, including terminators.
2. [specialize.larp](specialize.larp) queues a function once for each pair of declaration and interned type argument list. Registering a job before lowering its body allows recursive calls to refer back to the same instance. Each instance starts from the original symbolic types. New layouts and operations are checked after substitution. The queue allows 2,047 instances and limits chains of new instances to 128.
3. [lower.larp](lower.larp) produces typed MIR with explicit control flow and owner cleanup. [llvm.larp](llvm.larp) emits a hosted module with an entry wrapper, local slots in entry blocks, runtime bounds checks and bridges for C imports and exports. The emitter retains text when it can escape through a result or mutable view.
4. Zig or Clang consumes the module. The selected toolchain supplies the target triple, optimization, machine code and linking.

## Linking applications

The commands above include the runtime for ordinary hosted programs. Add the source files used by optional modules to the same compiler invocation.

| Import | Extra source |
|---|---|
| `std.thread` | `std/thread.c` |
| `std.sync` | `std/sync.c` |
| `std.net` | `std/net.c` |

For these modules use `-pthread` on Linux. For sockets on Windows link Winsock with `-lws2_32` in Zig or `ws2_32.lib` in MSVC-compatible Clang. Add application-specific C files for imported symbols. Use `--lib --llvm` for an object without a generated main wrapper, then compile it with `zig cc -c`.

## Automatic loop vectorization

For a binary expression with two direct indexed loads, the same range and disjointness checks dominate both the bulk loop and the four-element epilogue. Read-only views may overlap. A store can reuse its own input slot. Distinct overlapping output and input views take the scalar path. The emitter handles addition and subtraction in operand order, with four independent vector loads per input in a 16-element iteration.

The direct i64 product path processes four pairs at a time using independent scalar operations. This lets LLVM select native multiply-add instructions on AArch64 without synthesizing packed 64-bit multiplication. Reductions merge four partial sums before applying any hoisted uniform terms. All operations wrap. Remaining elements and faulting ranges follow the original loop.

The selection heuristic requires eight iterations for a simple update, twelve for a reduction, and four additional iterations for each disjointness check on an update. A combined sweep needs just four iterations. A small literal bound or fixed-size operand can rule out a vector prefix at compile time. Dynamic loops compare the remaining trip count against the same threshold before entering the prefix. These are conservative estimates of setup overhead. LLVM still optimizes the scalar loop.

Tasks with at least 96 MIR instructions and a loop entry request 64-byte function alignment. This keeps changes in the size of earlier functions from shifting a separately emitted loop within a cache line. Both LP and LP-base use this layout. Assembly tests inspect SSE2 or AVX on x86-64 and NEON on ARM64.

At `-O2` and `-O3`, [autovec.larp](autovec.larp) inspects checked MIR before emitting the entry jump of a counted loop. It accepts a strict upper bound, a unit increment and one indexed store or additive reduction over i64 values. Each access must use the counter itself. Arithmetic is limited to wrapping addition, subtraction and multiplication. Calls, division, shifted indices and early exits leave the original loop in place.

The generated guard checks the starting index, trip count and bounds of every buffer. For distinct source and destination views it also checks disjointness. A failed guard enters the original loop with its original index, preserving bounds errors. Otherwise the vector prefix processes four elements per iteration with 8-byte alignment. The original loop finishes the remaining zero to three elements. A reduction accumulates four partial sums and combines them with `llvm.vector.reduce.add`. Uniform terms can be applied after that sum.

[sweeps.larp](sweeps.larp) also recognizes a restricted outer loop that resets the index to zero, runs the inner loop and increments a second counter. An immutable flag may select the inner loop. The upper bound must be a literal from 2 through 2,147,483,647. For a nonnegative start, the emitter can sum affine updates over the outer counter using an arithmetic series. For example, repeating `a[i] <- a[i] + i + r` for `r` from zero through `k - 1` adds `k * i + k * (k - 1) / 2` per element. A map must read the same element once with coefficient one. Intermediate results must be unobservable. The vector prefix then runs once and each pass retains its scalar tail. Negative starts keep separate passes.

Use `--emit-ir` to inspect the `av*.body` and optional `av*.repeat` blocks. `--no-vectorize` turns off both LarProg transformations while preserving the selected LLVM optimization level. LLVM can still vectorize the original code. See the [differential tests](../tests/integration/autovec.py).

## Current scope

Pass `--freestanding --llvm` to the bootstrap executable to emit a module with `lp_start` and only the runtime declarations available in [freestanding.c](../runtime/freestanding.c). The same mode checks specialized MIR for unsupported operations before emitting a module. Use `larc build FILE --freestanding` to supply the required entry point, linker flags and runtime automatically. Names and annotations are resolved before specialization. Each queued task undergoes type inference and ownership analysis after substitution. The IR dump and type IDs are internal formats.
