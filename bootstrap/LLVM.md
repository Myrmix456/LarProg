# LLVM generation in LarProg

The [bootstrap entry point](check.larp) reads a root source file, loads imports, checks the graph and writes one LLVM module to standard output. Use `--llvm` for LLVM IR, `--mir` for [MIR](MIR.md) or `--symbols` for the symbol table. The modes are mutually exclusive. A failed validation writes a diagnostic instead of a module. Check the exit status before invoking a linker.

## Driver integration

Building the CMake target `larc` also builds `larc_seed` and two compiler executables. The seed first uses `--compiler=c` to build `stages/<config>/one/check`. It then invokes that executable to build `stages/<config>/two/check` from the same sources. Windows adds the `.exe` suffix. Both stages are host programs, including when a user requests a different output target.

The seed also compiles [larc.larp](larc.larp) with stage 1. CMake installs this driver and the second compiler side by side as `larc` and `larc-check`. The driver uses its sibling for `fmt`, `check`, `build` and `run`. It passes the source path and configured standard library directory as separate arguments. The first LLVM comment carries the runtime mode and optional standard modules. The driver reads that comment to select thread, synchronization and network support. Only the driver chooses linker inputs. An unsuccessful invocation stops before linking or publishing output files.

Use `--compiler=c` to compare against the C implementation or `--compiler=larprog` to explicitly request the default. For `check` the driver forwards `--diagnostics` and the selected validation mode directly to stage 2, without creating an IR file. For `fmt` it passes `--fmt --diagnostics` to stage 2. The [formatter](formatter.larp) writes the entry file to stdout after parsing the module graph. Parse errors go to stderr.

## Rebuilding the compiler

Run these commands from the repository root after [building larc](../README.md#getting-started). Use a UTF-8 output stream. The generated IR uses opaque pointers.

### PowerShell 7

```powershell
$larc = ".\build\local\compiler\larc.exe"
& $larc build bootstrap/check.larp --compiler=c -O2
if ($LASTEXITCODE) { throw "Stage 1 failed" }
.\check.exe bootstrap/check.larp --llvm > build/stage2.ll
if ($LASTEXITCODE) { throw "LLVM generation failed" }
zig cc build/stage2.ll std/mem.c std/string.c std/io.c std/platform.c runtime/fault.c -o build/stage2.exe
if ($LASTEXITCODE) { throw "Link failed" }
.\build\stage2.exe bootstrap/check.larp --llvm > build/rebuilt.ll
if ($LASTEXITCODE) { throw "Stage 2 failed" }
(Get-FileHash build/stage2.ll).Hash -eq (Get-FileHash build/rebuilt.ll).Hash
```

### Bash

```bash
set -e
./build/native/compiler/larc build bootstrap/check.larp --compiler=c -O2
./check bootstrap/check.larp --llvm > build/stage2.ll
zig cc build/stage2.ll std/mem.c std/string.c std/io.c std/platform.c runtime/fault.c -o build/stage2
./build/stage2 bootstrap/check.larp --llvm > build/rebuilt.ll
cmp build/stage2.ll build/rebuilt.ll
```

A matching result verifies repeatable LLVM output on the same host and source graph. The [integration test](../tests/integration/llvm.py) also uses stage 2 to compile and run programs, including nested generic calls, error propagation, Unicode text, custom allocators, threads and loopback TCP.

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

## Current scope

Pass `--freestanding --llvm` to the bootstrap executable to emit a module with `lp_start` and only the runtime declarations available in [freestanding.c](../runtime/freestanding.c). The same mode checks specialized MIR for unsupported operations before emitting a module. Use `larc build FILE --freestanding` to supply the required entry point, linker flags and runtime automatically. Names and annotations are resolved before specialization. Each queued task undergoes type inference and ownership analysis after substitution. The IR dump and type IDs are internal formats.
