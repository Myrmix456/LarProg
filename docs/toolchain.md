# Building and inspecting larger LarProg programs

The default driver and checker run LarProg code. The optional C17 frontend
continues to provide the smaller bootstrap language.

## Registry resolution

Aliases of a registry package share a release. Before requesting its manifest,
the resolver tests the candidate against all currently known requirements
for that package, including dependencies queued by other parents. A rejected
candidate consumes no recursive search budget. A version mismatch reports
the requesting package or local path and the alias. Requirements from a
discarded branch do not constrain later candidates. Transport and integrity
failures still stop resolution. A failed resolution leaves the lockfile intact.

## Low-memory builds

On Windows x64 with the Zig backend, try

```powershell
larc build examples/loop_control.larp --low-memory --incremental --profile
larc run examples/loop_control.larp --low-memory
```

The native driver compiles the LLVM module to an object with the requested
optimization level. It invokes `zig build-exe -j1` for the final link. This
can save memory at the cost of a longer build, especially while Zig populates
its system library cache. The option sets no hard memory limit. It does not
change the worker count of the resulting program. On a non-incremental build
`native_object` reports compilation and `native_backend` reports linking.

Use this option with hosted native executables and the LarProg frontend.
Cross builds, LTO, object-only output, the C seed, debugging and coverage
are excluded. Compile C link inputs to objects first, using a compatible
Windows GNU target. See the [whole-build measurements](../benchmarks/results/zig-windows.md).

## Frontend capacity and build reuse

The [loader](../bootstrap/modules.larp) starts with 32 file slots and a
4–512 KiB input buffer sized from the entry file. Initial token and AST
capacities are one slot per four bytes. It grows exhausted buffers geometrically and
retries loading in a fresh scope. An explicit stack orders imports. Literal
offsets and constant concatenations share a pool sized from the actual graph.
The current safety ceilings are 16,384 files, 64 MiB with file separators and
4,194,304 tokens with end markers. Memory demand depends on AST and MIR size.
Large graphs can exhaust physical memory before hitting a ceiling. Separate
package and specialization budgets still apply.

```sh
larc build examples/loop_control.larp --incremental --profile -O2
larc build examples/loop_control.larp --incremental --profile -O2
```

On the second build, look for `frontend_cache_hit` and `object_cache_hit`.
The driver checks the two entries independently.

1. The checked LLVM module in `.lar-cache/ir-*` is keyed by the checker
   executable and arguments. The driver compares SHA-256 digests of the
   entry file and every imported source, including staged package sources.
   Missing or changed inputs cause a full recheck, even when timestamps and
   sizes match. On a miss, the checker writes a temporary snapshot of the
   inputs it actually used. The driver retains their paths and digests.
2. The native object in `.lar-cache/obj-*` depends on the generated LLVM IR
   and the backend path, size, modification time and flags. A comment-only
   edit can preserve the object. Different IR rebuilds the whole object.
3. Executable builds link again so external libraries can change independently.

Checksums detect accidental corruption and misplaced entries. Keep the
cache private to a trusted checkout. Rebuild with a fresh cache when
changing toolchains or environment settings. Entries larger than 256 MiB or
an unavailable hash provider bypass caching. The [incremental tests](../tests/integration/incremental.py)
cover a damaged cache, changed sources and a transitive package edit.

## Borrow lifetimes

The checker can retire a view after its last use in the declaring block. A
use in a loop keeps the view live until the loop exits, including back edges.
A conditional use keeps it live through the entire conditional. When a view
is reborrowed, its lifetime covers the final use of each descendant. An
unused guard retains its loan until the end of its block. A mutable parameter
requires exclusive access even when the argument is a named view. The
checker follows immutable copies of a local address when checking calls
and dereferences against live loans. It cannot infer the origin of a raw
pointer returned from C.

```larp
task main() -> i64 {
    vary xs = heap(3);
    xs[0] <- 42;
    bind view = edit(xs);
    show view[0];
    free(xs);
    give 0;
}
```

Moving `free(xs)` before the read is rejected. Conflicting accesses nested
inside the argument list of one call are checked as well. Workers take an
integer and a named task. Borrowed buffers and capturing closures cannot be
sent to workers as safe arguments. Foreign calls in `unsafe` still require an
independent lifetime and synchronization review.

## Structural interfaces and associated types

Diagnostic `E426` identifies the concrete type, the failed trait and the
missing requirement or signature conflict. For a field mismatch it also
reports the expected and actual types.

Declare associated types before fields or methods. Supply all types in
declaration order or omit the list to infer them from the concrete record,
receiver signatures and closure fields. Each occurrence of a slot must
agree, including inside nested generic types. An unused slot requires an
explicit argument. Inference is local to each bound. In the example below
`Source + Named` infers the same item type as `Source[i64] + Named`.
The native compiler infers omitted task and record type arguments from operands. Supply the entire list explicitly when a parameter appears only in the result or a bound. The C17 seed still requires explicit arguments.

```larp
trait Source { type Item; task value() -> Item; }
trait Named { name: text; }
record Point { name: text; x: i64; }
task value(p: Point) -> i64 { give p.x; }

task read_value[T: Source[i64] + Named](p: T) -> i64 {
    give p.value();
}
task main() -> i64 {
    show read_value[Point](Point("sample", 42));
    give 0;
}
```

A record can also provide a method as a typed closure field. The compiler
checks the field signature against the trait. Each instance selects its own
implementation at runtime. A matching in-scope receiver task takes priority.

```larp
trait Operation { task apply(i64) -> i64; }
record Action { apply: Closure[i64, i64]; }

task dispatch[T: Operation](action: T) -> i64 { give action.apply(6); }

task main() -> i64 {
    bind a = Action(task(x: i64) -> i64 { give x * 7; });
    bind b = Action(task(x: i64) -> i64 { give x + 7; });
    bind actions = [a, b];
    show dispatch[Action](actions[0]);
    show dispatch[Action](actions[1]);
    give 0;
}
```

[Custom-key maps](../std/keyed.larp) use `keyed::Entry[K,V]` and
`keyed::Ops[K]` with typed hash and equality closures. Use the same operations
for the whole lifetime of a map. Equal keys must have equal, stable hashes.
Use `grow` to insert or update a key, a read-only slice for lookup and
`edit` for deletion. See [the record-key example and collision test](../tests/integration/contracts.py).

## Tasks, channels and devices

- [Futures and channels](../std/ASYNC.md) cover lightweight queued jobs,
  dedicated threads and bounded queues of integers. Pool jobs execute to
  completion. Blocking inside a task occupies one worker.
- [Asynchronous I/O](../std/AIO.md) uses dynamic job storage, a separate pool
  for files and HTTP and per-socket TCP waits with IOCP or epoll.
- [OpenCL example](../examples/gpu.larp) uses `gpu::axpy` and `gpu::multiply`
  on equal-length i64 slices. The first computes `dst[i] = a[i] * scale + b[i]`.
  The second computes `dst[i] = a[i] * b[i]`. Both use wrapping arithmetic.

GPU calls return `Ok(true)` on a GPU and `Ok(false)` for the CPU fallback or
empty input. Errors during allocation, compilation or dispatch return `Err`.
The runtime discovers the OpenCL loader dynamically. Set `LARPROG_DISABLE_GPU=1`
before launching to force CPU execution. Staging and kernel creation have a
fixed cost per call. Measure the complete operation for the intended workload.

## CPU optimization and profiling

```sh
larc build program.larp -O3 --lto
larc build program.larp -O3 --cpu=native
larc build program.larp -O3 --profile
```

`--lto` emits LLVM ThinLTO bitcode and uses LLD for linking. Precompiled
machine-code libraries remain opaque. `--cpu=native` tunes for the build CPU
and may produce a binary incompatible with older machines. CPU tuning and
PGO require fresh objects. All three options target hosted native builds.

With Clang, compiler-rt's profile runtime and matching LLVM tools installed,
train on representative inputs. The following example uses a POSIX shell.

```sh
larc build program.larp -O3 --pgo-generate
LLVM_PROFILE_FILE="run-%p.profraw" ./program
llvm-profdata merge run-*.profraw -o training.profdata
larc build program.larp -O3 --pgo-use training.profdata
```

The Zig backend rejects PGO. `--profile` reports compiler phase times on
stderr. The optimizer proves bounds on fixed-array indices using nonnegative
literals, zero-extended byte and u32 values, bounded arithmetic and positive
constant remainders. Unknown signs and possible overflow preserve checks.
At `-O2` and `-O3` the loop vectorizer also recognizes reversed unit additions
and inclusive constant endpoints when a half-open equivalent cannot wrap.

## Cross compilation

```larp
export "C" task twice(n: i64) -> i64 { give n * 2; }
```

Save this as `kernel.larp`. Use Zig or Clang with the required LLVM backends.
A linked WebAssembly module requires Zig or a matching `wasm-ld`.

```sh
larc build kernel.larp --target wasm32-freestanding -O2
larc build kernel.larp --emit-obj --target aarch64-macos -O2
```

The first command produces `kernel.wasm` with an exported `twice` function.
It has no hosted runtime. Use self-contained numeric functions. Additional
object-only targets are `x86_64-macos`, `aarch64-ios`, `aarch64-windows`,
and `aarch64-linux-android`. Their foreign signatures are
restricted to fixed-width scalars. Link these objects with the destination
SDK. Native applications and self-hosting are tested on Linux x64 and ARM64
and Windows x64. See [target checks](../tests/integration/targets.py).

For Linux RV64, use `larc build examples/freestanding.larp --target riscv64-linux --freestanding -O2`
with Zig or Clang and LLD. This produces a static ELF with direct write and
exit system calls. Use `qemu-riscv64 ./freestanding` on a Linux host with
QEMU user mode. Hosted builds remain unavailable. Scalar C ABI objects
are available with `--emit-obj`.

## Bitwise loop vectorization

The self-hosted backend can process four i64 elements at once in eligible
unit-stride maps and sums at `-O2` and `-O3`. Each shift count is masked
to six bits before shifting. Right shifts preserve the sign. Bitwise
expressions stay inside the reduction and run on every outer iteration.
The scalar loop handles short inputs and tails. Use `--no-vectorize` to
compare the compiler's scalar lowering on the same input.

## Development tools

| Command | Result |
|---|---|
| `larc lsp` | Local stdio server with diagnostics, hover, completion, symbols, definitions, workspace references and checked local and cross-file rename |
| `larc doc FILE.larp` | Public declarations and preceding line comments as Markdown on stdout |
| `larc lint FILE.larp` | Compiler validation and warnings about bindings with no resolved uses |
| `larc debug FILE.larp` | Console line stepping on the main thread of the entry file |
| `larc coverage FILE.larp` | Entry-file line visit counts on stderr, program output on stdout |
| `larc publish ROOT --dry-run` | Check a library and preview its release digests without uploading |

Use `step`, `break LINE`, `clear`, `continue` and `quit` at the debugger prompt.
The debugger shares stdin with the program. It supports one active breakpoint.
Coverage counts generated code locations and can revisit a line within a
single expression. It does not report branch coverage. The [VS Code client](../editors/vscode)
starts the language server. The server checks a temporary copy of the import graph with open buffers overlaid. Completion and document symbols use a lexical index.
Cross-file references and unused-binding warnings use the compiler's name
resolution. Rename supports local bindings, parameters, pattern bindings and
public tasks, records, choices, traits and constants in workspace roots.
It rechecks proposed edits together and rejects name capture or conflicting
resolutions across entry points. Invalid candidate importers can block a
rename. Reference searches omit invalid graphs. See the [editor guide](../editors/vscode/README.md)
for search boundaries and file version handling. Tool scripts use the Python interpreter recorded
by CMake. See [package publication](registry.md#publishing-a-library).
