# LarProg

**A statically typed, native programming language designed for performance, explicit memory control, and systems programming.**

![Version](https://img.shields.io/badge/version-0.5.0-blue)
![Status](https://img.shields.io/badge/status-experimental-orange)
![Compiler](https://img.shields.io/badge/compiler-LarProg%20%2B%20C17-blue)
![Backend](https://img.shields.io/badge/backend-LLVM-654FF0)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey)
![Architecture](https://img.shields.io/badge/architecture-x86__64%20%7C%20ARM64-blue)
![License](https://img.shields.io/badge/license-MIT-green)
[![CI](https://github.com/Myrmix456/LarProg/actions/workflows/test.yml/badge.svg)](https://github.com/Myrmix456/LarProg/actions/workflows/test.yml)

LarProg is an experimental general-purpose programming language that combines low-level control with expressive syntax, static typing, ownership-based memory analysis, and a modern native compilation pipeline.

The LarProg compiler, `larc`, performs lexical, syntactic, and semantic analysis, verifies memory ownership rules, lowers programs into a custom intermediate representation (MIR), and generates native machine code through LLVM.

Compiled programs execute directly on the target platform without requiring a virtual machine, interpreter, or garbage collector.

[Getting Started](#getting-started) · [Application Guide](docs/application-development.md) · [Language Features](#language-features) · [Architecture](#compiler-architecture) · [Standard Library](#standard-library) · [Roadmap](ROADMAP.md)

---

<details>
<summary>Contents</summary>

| Start here | Write LarProg | Work on the compiler |
|---|---|---|
| [Overview](#overview) | [Types and syntax](#type-system) | [Architecture](#compiler-architecture) |
| [First program](#hello-larprog) | [Memory](#memory-management) | [Self-hosting](#self-hosting) |
| [Build instructions](#getting-started) | [Errors](#error-handling) | [Inspect MIR](#inspecting-bootstrap-mir) · [Emit LLVM](#generating-llvm-ir-in-larprog) |
| [Compiler commands](#compiler-interface) | [Standard library](#standard-library) | [Testing](#testing-and-quality-assurance) |
| [Examples](#examples) | [C interop](#c-interoperability) | [Roadmap](#development-roadmap) |
| [Limits](#current-limitations) | [Threads and TCP](#concurrency-and-networking) | [Contributing](#contributing) |

</details>

## Overview

LarProg targets Windows on x86-64 and Linux on x86-64 and ARM64. A program can use a fixed array for local data, pass a mutable slice to another module, and return a typed error without an exception runtime. The compiler tracks which paths still own a buffer and inserts cleanup at scope exits.

The [toolchain guide](docs/toolchain.md) walks through larger builds, borrow lifetimes, associated types, worker pools, CPU tuning, cross-compilation and debugging. For editor support, install the [VS Code extension](editors/vscode) and point it at the self-hosted `larc` executable.

The project includes two compiler implementations at different stages.

| Goal | Entry point | Output |
|---|---|---|
| Build or run a native program | [`larc`](bootstrap/larc.larp) | Executable, object file, LLVM IR or assembly |
| Study the compiler in LarProg | [`bootstrap/check.larp`](bootstrap/check.larp) | Diagnostics, symbol tables, specialized MIR or LLVM IR |
| Follow a complete example | [`examples/modules/main.larp`](examples/modules/main.larp) | A calculation across three modules with explicit error handling |
| Speed up a repeat build | [`larc build FILE --incremental --profile`](docs/toolchain.md#frontend-capacity-and-build-reuse) | Reusable LLVM IR, native objects and separate cache timings |
| Reduce peak memory on Windows with Zig | [`larc build FILE --low-memory`](docs/toolchain.md#low-memory-builds) | One Zig link job, compatible with incremental builds |
| Inspect a program | [`larc lint`, `debug`, `coverage`, `doc`](docs/toolchain.md#development-tools) | Warnings, line stepping, visit counts or public API documentation |
| Publish a library | [`larc publish ROOT --dry-run`](docs/registry.md#publishing-a-library) | A preview of the version and release checksums |

> **Development status**
>
> LarProg is currently an experimental project at version **0.5.0**. The language specification, compiler internals, standard library APIs, and ownership semantics remain subject to change.
>
> Production stability and complete memory safety are not guaranteed at this stage.

## Design Philosophy

LarProg is built around several fundamental engineering principles.

### Native execution

Programs are compiled ahead of time into machine code for the target architecture.

The language does not depend on a virtual machine, bytecode interpreter, or managed execution environment.

### Explicit resource management

Memory allocation, ownership transfers, mutable access, and resource lifetimes are represented through explicit language constructs.

The objective is to provide developers with direct control over resources while detecting invalid operations during compilation wherever possible.

### Predictable performance

LarProg avoids mandatory garbage collection and aims to minimize unnecessary runtime overhead.

Performance-sensitive operations should remain understandable and measurable at both the source-code and machine-code levels.

### Expressive syntax

Language constructs are designed to remain readable without sacrificing low-level capabilities.

LarProg introduces its own vocabulary for declarations, functions, control flow, ownership, and resource access.

### Compile-time correctness

The compiler attempts to detect invalid operations before executable code is generated.

Static type checking, ownership analysis, control-flow validation, and diagnostic reporting are central components of the compilation process.

### Progressive self-hosting

The LarProg driver and compiler can [rebuild themselves](#rebuilding-with-larprog) after the initial C17 bootstrap. Each generation compiles the next from LarProg sources and links against prebuilt native support objects.

## Language Features

| Feature | Description |
|---|---|
| Static typing | Compile-time verification of types and expressions |
| Native compilation | Ahead-of-time machine-code generation through LLVM |
| Custom MIR | Dedicated intermediate representation for compiler lowering |
| Ownership analysis | Compile-time validation of supported ownership operations |
| Mutable access | Exclusive access through `edit` |
| Generics | Parameterized functions and records, multiple structural bounds, associated types and closure-backed methods |
| Callables | Receiver syntax, typed anonymous tasks, shared mutable captures and partial application |
| Constants | Compile-time constant evaluation |
| Choice types | Algebraic variants with associated payloads |
| Pattern matching | Structured and exhaustive variant analysis |
| Loop control | [`break` and `continue`](examples/loop_control.larp) with cleanup of iteration-local owners |
| Error propagation | Explicit result handling through the `?` operator |
| Slices | Access to contiguous memory without unnecessary copying |
| Typed memory | Heap allocations, arenas, and memory pools |
| Modules | Multi-file programs and namespace-based imports |
| UTF-8 text | Text processing with byte and character-length operations |
| C interoperability | Imports and exports, typed pointers, native floats and numeric records |
| Concurrency | Native threads, worker pools, bounded channels, mutexes, pollable futures and asynchronous I/O |
| Networking | DNS, TCP and UDP over IPv4 and IPv6, HTTP(S) requests with UTF-8 bodies |
| Projects | Local and registry dependencies, version resolution, lockfiles and a REPL |
| Freestanding mode | Restricted native compilation without the standard CRT |
| Code formatting | Built-in source-code formatter |
| Cross-compilation | Windows x86-64 and Linux x86-64 or ARM64 through Zig |

## Hello, LarProg

The [first program](examples/freestanding.larp) reverses an array in place and prints its sum.

```text
use std.collections as seq;

task main() -> i64 {
    vary data = [12, 20, 10];

    bind count = seq::reverse[i64](edit(data));

    show "LarProg";
    show seq::sum(data[:count]);

    give 0;
}
```

After [building the compiler](#getting-started), run `larc run examples/freestanding.larp -O2`. The output is

```text
LarProg
42
```

The import gives `std.collections` the local name `seq`. The call to `reverse[i64]` borrows the array exclusively for the duration of the call and returns its length. The expression `data[:count]` then creates a read-only view over those same elements. To observe the mutation, add `show data[0];` after the call to `reverse`. It prints `10`.

### Loop control

`cycle` checks its condition before each iteration. Use `continue;` to skip a reading and `break;` to stop at the end of a batch.

```larp
bind readings = [3, -1, 4, 5, 0, 100];
vary i = 0;
vary total = 0;
cycle i < len(readings) {
    bind value = readings[i];
    i <- i + 1;
    when value == 0 { break; }
    when value < 0 { continue; }
    total <- total + value;
}
show total;
```

Run [the complete example](examples/loop_control.larp) with `larc run examples/loop_control.larp`. It prints `12`. Both transfers target the innermost loop in the current task. On either path, the compiler releases resources owned by scopes being left. A `continue` must preserve the ownership state at loop entry. After a `break`, an outer value can be used only if it remains live on every exit path.

## Compiler Architecture

By default, `larc check`, `larc fmt`, `larc build` and `larc run` use the **stage 2 compiler written in LarProg**. The [LarProg driver](bootstrap/larc.larp) parses arguments, selects the target, invokes the compiler, chooses linker inputs and launches programs. A small [native adapter](compiler/src/driver/host.c) handles process and filesystem operations. The reference C compiler provides the initial bootstrap and an explicit comparison mode.

```mermaid
flowchart TD
    A[LarProg Source Code] --> B[Lexer]
    B --> C[Parser]
    C --> D[Abstract Syntax Tree]
    D --> E[Semantic Analysis]
    E --> F[Type Checking]
    F --> G[Ownership and Memory Analysis]
    G --> H[LarProg MIR]
    H --> I[LLVM IR]
    I --> J[LLVM Optimization and Code Generation]
    J --> K[Object Code]
    K --> L[Linker]
    L --> M[Native Executable]
```

### Lexical analysis

The lexer transforms source files into a structured token stream.

Tokens represent language keywords, identifiers, literals, operators, punctuation, and other syntactic elements.

### Syntax analysis

The parser processes the token stream and constructs an abstract syntax tree representing the structure of the program.

The formal grammar is documented in the [EBNF specification](docs/grammar/0.5.ebnf).

### Semantic analysis

Semantic analysis resolves declarations, validates expressions, processes module dependencies, and verifies language-level constraints.

This stage establishes the information required for subsequent type checking and code generation.

### Type checking

The compiler validates expression types, function signatures, return values, generic parameters, and supported type conversions.

Invalid type operations are rejected before native code generation.

### Ownership and memory analysis

The ownership analysis stage verifies supported resource operations across control-flow paths.

Its responsibilities include detecting invalid accesses to released resources and validating exclusive mutable access.

### Mid-level intermediate representation

Both compilers lower expressions to typed temporary values. A mutable binding lives in a slot. Branches target explicit labels, and early returns include cleanup for active owners. See [the C implementation](compiler/src/ir/lower.c) and [the LarProg implementation](bootstrap/lower.larp).

The compiler resolves names and annotations before specialization. It infers expression types and checks ownership in a generic task body for each distinct set of type arguments used by the program. A successful check of an unused generic task does not guarantee that all future specializations will type-check.

The bootstrap compiler exposes [graph-local MIR](#inspecting-bootstrap-mir). It folds constant initializers before lowering, specializes generic tasks for each distinct type list and passes the concrete instructions to its [LLVM backend](bootstrap/llvm.larp).

### LLVM backend

The compiler lowers MIR into LLVM IR and delegates target-specific optimization and machine-code generation to the LLVM-based toolchain.

This architecture allows LarProg to benefit from an established compiler infrastructure while maintaining its own frontend, semantic rules, and intermediate representation.

### Linking

Generated object code is linked into native executables or emitted as object files for integration with external software.

Depending on the selected compilation mode, the toolchain may use Zig, Clang, system linkers, and platform-specific runtime components.

For additional implementation details, see the [compiler architecture documentation](docs/architecture/README.md).

## Type System

A `task` declares a function. Its parameters and return value have explicit types. Local declarations can use inference or a type annotation.

| Form | Meaning | Example |
|---|---|---|
| `bind` | Immutable local binding | `bind answer: i64 = 42;` |
| `vary` and `<-` | Mutable local and assignment | `vary x = 1; x <- x + 1;` |
| `const` | Compile-time expression | `const Width = 2 + 2;` |
| `[T; N]` | Fixed-size array | `bind a: [i64; 2] = [3, 5];` |
| `[]T` | Read-only view | `bind xs: []i64 = a[:];` |
| `mut []T` | Exclusive mutable view | `bind ys = edit(data[1:3]);` |
| `record` | Named fields | `record Point { x: i64; y: i64; }` |
| `choice` | Tagged alternatives | `choice Event { Closed; Click(Point); }` |
| `Result[T, E]` | Success or error | `Result[i64, text]` |

### Numbers, traits and methods

The self-hosted compiler supports `i64`, `u8` (also spelled `byte`), `u32`, `usize`, `f32`, `f64`, `char`, `bool` and UTF-8 `text`. Decimal fractions default to `f64`. Arithmetic uses operands of the same type. Write `f32(1.5)` or `f64(count)` to convert explicitly.

The following program prints `7.5`. The compiler resolves `p.scaled(3.0)` to `scaled(p, 3.0)` and checks the requested method signature when specializing `measure`.

```larp
record Point { x: f64; }
trait Scalable { task scaled(f64) -> f64; }

task scaled(p: Point, by: f64) -> f64 { give p.x * by; }
task measure[T: Scalable](p: T) -> f64 { give p.scaled(3.0); }

task main() -> i64 {
    show measure[Point](Point(2.5));
    give 0;
}
```

See the [application guide](docs/application-development.md#scalar-types-and-record-receivers) for numeric conversions, structural requirements and escaping closures. The C17 seed implements the earlier language subset. Use the default compiler for these features.

### Records, choices and exhaustive matching

This complete program prints `42`. Adding a new variant to `Event` requires updating the match or supplying a catch-all arm.

```text
record Point { x: i64; y: i64; }
choice Event { Closed; Click(Point); }

task handle(event: Event) -> i64 {
    match event {
        Closed { give 0; }
        Click(p) { give p.x + p.y; }
    }
}

task main() -> i64 {
    show handle(Event.Click(Point(12, 30)));
    give 0;
}
```

The [extended example](examples/match.larp) adds a text payload, a wildcard and an owner that outlives some arms. [Generic records and tasks](examples/generics.larp) use square brackets for type arguments.

### Text and offsets

A `text` value contains UTF-8. For `"π"`, `len` returns one Unicode scalar and `bytes` returns two bytes. A scalar count can differ from the number of characters a reader sees on screen. The compiler reports source locations as byte offsets. See [text operations](examples/text.larp) and [reading UTF-8 files](examples/source.larp).

## Memory Management

Memory management is a central component of LarProg's design.

Unlike garbage-collected languages, LarProg does not require a tracing garbage collector to manage dynamically allocated resources.

Instead, the language combines explicit resource operations with compile-time ownership analysis.

### Ownership

The compiler tracks supported ownership operations to determine whether a resource remains valid at a particular point in the program.

Ownership information is analyzed across control-flow branches, allowing the compiler to reject certain invalid accesses.

### Exclusive mutable access

The `edit` construct provides exclusive mutable access to a value.

```text
vary data = [12, 20, 10];

bind count = seq::reverse[i64](edit(data));
```

This allows a function to modify the original data without requiring an additional copy of the array.

### Slices

Slices provide access to a contiguous region of existing memory.

```text
show seq::sum(data[:count]);
```

They allow algorithms to operate on existing data without duplicating the underlying elements.

### Allocation strategies

The storage model determines when a value can be released.

| Mechanism | Purpose |
|---|---|
| Heap allocation | Explicitly allocated dynamic memory |
| Arrays | Fixed-size contiguous collections |
| Slices | Views into existing contiguous memory |
| Arenas | Grouped allocation and lifetime management |
| Memory pools | Structured allocation of typed memory blocks |

These mechanisms allow developers to select allocation strategies appropriate for different workloads.

### Control-flow-sensitive ownership

Ownership analysis considers resource state across different execution paths.

This example frees a buffer on only one path.

```text
bind b = heap(1);

when read() == 1 {
    free(b);
}

give b[0];
```

The resource is released in one branch but remains valid in another.

After the branches merge, the compiler cannot guarantee that accessing `b[0]` is valid.

This example is rejected by the ownership checker and is covered by the [`E411` regression test](tests/memory/E411.larp).

Return immediately from the branch that frees the buffer.

```text
bind b = heap(1);

when read() == 1 {
    free(b);
    give 0;
}

give b[0];
```

The final read now runs only when the buffer is live. Returning from this path releases the buffer automatically. A slot cleared by `free` or `move` has no remaining resource to release.

### Choosing storage

| Storage | Use case | Lifetime |
|---|---|---|
| Local array | Known element count | Lexical scope |
| [Heap](examples/memory.larp) | Individually owned buffer | Move ownership, call `free` or leave the scope |
| [Arena](examples/typed_memory.larp) | Many allocations with a shared lifetime | Release the arena together with its regions |
| [Custom pool](examples/allocator.larp) | Select and reuse contiguous ranges | Release individual leases before the pool |

A placement function receives a read-only occupancy map and a requested element count. It returns a starting index or `-1` when no range fits. [The typed example](examples/typed_memory.larp) stores two-element arrays in a pool and records containing text in an arena.

See [`examples/branches.larp`](examples/branches.larp) for a complete example.

> LarProg's ownership model is under active development. Existing checks should not be interpreted as a formal guarantee that all possible memory-safety violations are prevented.

## Error Handling

A function returning `Result[T, E]` produces either `Ok(value)` or `Err(reason)`. The postfix `?` extracts a successful value. On failure it returns the same error from the enclosing function, which may have a different success type.

```text
task divide(n: i64, d: i64) -> Result[i64, text] {
    when d == 0 { give Err("division by zero"); }
    give Ok(n / d);
}

task valid(d: i64) -> Result[bool, text] {
    bind scratch = heap(8);
    bind answer = divide(84, d)?;
    give Ok(answer == 42);
}

task main() -> i64 {
    match valid(read()) {
        Ok(value) { show value; }
        Err(reason) { show reason; }
    }
    give 0;
}
```

With input `2`, `show` prints `1` for the boolean value `true`. With input `0`, the program prints `division by zero`. Both exits from `valid` release `scratch`. The [repository example](examples/result.larp) also constructs an explicitly typed `Result` and prints a final message.

## Standard Library

Import a module with `use std.string;` and call a public task with `string::parse_i64("42")`. Use `as` to choose a shorter local name. The links below open the implementations.

| Module | Operations |
|---|---|
| [std.collections](std/collections.larp) | Reverse, sum, sort in place and traverse circular buffers with a positive or negative stride |
| [std.simd](std/simd.larp) | Sum i64 slices, compute a checked dot product, add a scalar in place or generate a modular sequence |
| [std.mem](std/mem.larp) | Fill and copy typed slices |
| [std.sparse](std/sparse.larp) | Store nonzero i64 values in a bounded table with a separate logical length |
| [std.math](std/math.larp) | Integer bounds, min, max and checked clamp |
| [std.string](std/string.larp) | Prefix and suffix checks, decimal integer parsing |
| [std.io](std/io.larp) | Read an integer or print a line |
| [std.fs](std/fs.larp) | Read UTF-8, write, append and query file size |
| [std.os](std/os.larp) | Command-line arguments and environment checks |
| [std.time](std/time.larp) | Unix time in seconds |
| [std.thread](std/thread.larp) | Spawn and join workers |
| [std.sync](std/sync.larp) | Synchronize access to a shared integer |
| [std.vec](std/vec.larp) and [std.maps](std/maps.larp) | Vectors, text-keyed hash maps, sets and cursor iteration with explicit storage |
| [std.dynamic](docs/application-development.md#vectors-maps-and-sets) | Grow a vector or rehash a map or set through an exclusive borrow of its backing buffer |
| [std.strings](std/strings.larp) | Immutable String values, split, find, replace, join and format |
| [std.json](std/json.larp) and [std.csv](std/csv.larp) | Validate JSON, select values, quote strings and process CSV records |
| [std.regex](std/regex.larp) | Match and search a documented subset of regular expressions |
| [std.random](std/random.larp) and [std.hash](std/hash.larp) | Deterministic pseudo-random numbers and non-cryptographic hashing |
| [std.stream](std/stream.larp) | Read and write files incrementally by byte or line |
| [std.async](std/ASYNC.md) | Poll a worker and await its result |
| [std.aio](std/AIO.md) | Submit file operations and HTTP(S) requests, wait for a TCP byte, poll, set timeouts or cancel |
| [std.net](std/NETWORK.md) and [std.http](std/http.larp) | Resolve names, open TCP and UDP sockets and retrieve HTTP or HTTPS resources |
| [std.sqlite](std/SQLITE.md) | Work with SQLite databases and prepared statements |
| [std.gui](examples/gui.larp) | Draw on a native Win32 or SDL2 canvas |
| [std.testing](std/testing.larp) | Assertions and equality checks returning results |

The [library reference](std/README.md) includes return values, failure cases and resource lifetime rules.

## Platform Support

The driver selects the native target by default. Use `--target` with `build` for another platform.

| Target | Architecture | Target identifier |
|---|---|---|
| Windows | x86-64 | `x86_64-windows` |
| Linux | x86-64 | `x86_64-linux` |
| Linux | ARM64 | `aarch64-linux` |

Cross-compilation is available through the Zig-based toolchain.

Native compilation can also use Clang together with the appropriate system linker and C runtime.

On an ARM64 Linux host, CI builds the compiler with Clang and exercises the [C ABI](tests/integration/abi_bridge.py) through both compiler frontends at `-O0` and `-O3`. The test passes more than eight integer and pointer arguments in each direction and checks signed C integers, 64-bit values, text, pointer writes and stack alignment.

```bash
larc build examples/ffi.larp --link examples/ffi.c --target aarch64-linux -O3
larc build examples/freestanding.larp --freestanding --target aarch64-linux
```

## Getting Started

### Prerequisites

The default commands use Zig and Ninja. Native builds can also use Clang with a system linker and CRT.

| Dependency | Requirement |
|---|---|
| CMake | Version 3.20 or newer |
| Ninja | Build system |
| Python | Version 3.9 or newer, for testing |
| Zig | Toolchain with LLVM IR support |
| Clang | Version 16 or newer, as an alternative native toolchain |
| Git | Repository management |

### Clone the repository

```bash
git clone https://github.com/Myrmix456/LarProg.git
cd LarProg
```

All subsequent commands should be executed from the repository root.

### Windows

Run the build script from PowerShell.

```powershell
.\scripts\build.ps1
```

The build script configures CMake, builds the compiler, and executes the CTest suite.

Save the compiler path in your session and run the first example.

```powershell
$larc = ".\build\local\compiler\larc.exe"

& $larc --version
& $larc run examples/freestanding.larp -O2
```

The program prints two lines.

```text
LarProg
42
```

During the initial build, Zig initializes its compilation cache in `build/zig-cache`.

### Linux

Configure a Release build with Zig as the C compiler.

```bash
cmake -S . -B build/native -G Ninja \
  "-DCMAKE_C_COMPILER=zig;cc" \
  -DCMAKE_BUILD_TYPE=Release

cmake --build build/native
```

Run CTest in the configured build directory.

```bash
ctest --test-dir build/native --output-on-failure
```

Use the resulting executable to run the first example.

```bash
larc=./build/native/compiler/larc

"$larc" --version
"$larc" run examples/freestanding.larp -O2
```

### Linux development build with sanitizers

For compiler development and debugging, LarProg can be built using Clang with AddressSanitizer and UndefinedBehaviorSanitizer.

```bash
cmake -S . -B build/check \
  -DCMAKE_C_COMPILER=clang \
  -DLP_CC="$(command -v clang)" \
  -DSANITIZE=ON \
  -DCMAKE_BUILD_TYPE=Debug

cmake --build build/check

ctest --test-dir build/check --output-on-failure
```

Sanitizers are applied to the corresponding CMake targets.

Programs independently generated by `larc` during testing use their own compilation parameters.

## Compiler Interface

### Selecting the compiler

CMake builds both compiler stages automatically. Run the following commands from the repository root with `larc` on your path, or substitute the path from [Getting Started](#getting-started).

```bash
larc build examples/generics.larp -O2 --emit-ir
larc run examples/generics.larp --compiler=larprog
larc run examples/generics.larp --compiler=c
```

The first two commands use the same LarProg backend. The last uses the C implementation for comparison. The first line of `generics.ll` begins with `; LarProg hosted` when the stage 2 compiler produced it. Compiler selection applies to `check`, `fmt`, `build` and `run`, including `--freestanding`. A failed stage 2 compilation returns an error without retrying a different compiler.

Keep `larc`, `larc-check` and `larc.paths` together. The driver reads tool and source paths only from the configuration beside the executable. Treat this file as trusted executable configuration. Rebuild the `larc` target after changing the compiler sources.

### Rebuilding with LarProg

After the initial CMake build, use the installed compiler to rebuild both the driver and the checker from the current LarProg sources. Each invocation needs a new directory under an existing parent.

```powershell
.\build\local\compiler\larc.exe selfhost build\third --emit-ir
.\build\third\larc.exe selfhost build\fourth --emit-ir
.\build\fourth\larc.exe run examples/generics.larp
```

```bash
./build/native/compiler/larc selfhost build/third --emit-ir
./build/third/larc selfhost build/fourth --emit-ir
./build/fourth/larc run examples/generics.larp
```

Each new pair uses the original source tree, configured Zig or Clang toolchain and prebuilt runtime objects. The self-hosting path invokes neither the C17 seed nor a C source compilation. Use CMake again after editing the native runtime, changing the toolchain or moving the checkout. The optional `--emit-ir` keeps `larc.ll` and `larc-check.ll` for [reproducibility checks](bootstrap/LLVM.md#rebuilding-the-compiler).

### Stage 4 verification

To verify the bootstrap on a configured build tree, use one of these commands. The `stage4` target builds the prerequisites and runs the same `bootstrap/stage4` check included in `larc test`.

```powershell
cmake --build build/local --target stage4 --config Release
```

```bash
cmake --build build/native --target stage4
```

The [verifier](tests/integration/stage4.py) copies the source inputs into a temporary directory, configures a fresh CMake tree and rebuilds the C seed and runtime objects there. This check needs the bootstrap toolchain. Each tree independently builds Stage 3 and then Stage 4. It compares all bytes of `larc`, `larc-check` and their two LLVM IR files. It also replays the registered suites for each generation. Each suite must succeed and produce identical stdout and stderr. The report at `compiler/stages/<configuration>/stage4.json` under the build directory records SHA-256 digests and exit codes. A mismatch fails the target.

Each build has its own `larc.paths` file. The verifier checks the local paths separately and requires matching binaries and IR across all four self-builds. It compares test results within each platform. Windows PE files and Linux ELF files have different formats.

[GitHub Actions](https://github.com/Myrmix456/LarProg/actions/workflows/test.yml) runs Stage 4 independently on Ubuntu x86-64, Ubuntu ARM64 and Windows x86-64. Each successful job publishes its own `stage4.json`. Results apply to the same sources, configuration, target and toolchain version.

Source files can use either `.larp` or `.lar`. In the commands below, replace `larc` with the path to your built compiler.

### Available commands

| Command | Description |
|---|---|
| `larc --version` | Display compiler version information |
| `larc new <directory> [--lib]` | Create an application or library |
| `larc add <alias> <path>` | Add a local library dependency |
| `larc add name@^1.2.0` | Add a versioned library from the configured registry |
| `larc update` | Re-evaluate the package graph using current registry indexes |
| `larc lock` | Refresh the resolved graph in `Lar.lock` |
| `larc run --locked` | Run the current project with its existing lockfile |
| `larc repl` | Start an interactive session |
| `larc check <file>` | Perform analysis without generating executable code |
| `larc check <file> --lib` | Analyze a module without an entry point |
| `larc build <file>` | Compile a native executable |
| `larc run <file>` | Compile and execute a program |
| `larc fmt <file>` | Parse the module graph and print only the formatted entry file. Input files remain unchanged. |
| `larc selfhost <new-directory> [--emit-ir]` | Rebuild the driver and checker using the current pair |
| `larc test` | Execute the test suite associated with the current build |

### A project with a dependency

```sh
larc new common --lib
larc new demo
cd demo
larc add helper ../common
larc check --locked
larc run --locked
```

Import `helper` in `src/main.larp` to call the library. The [project walkthrough](docs/application-development.md#packages-and-lockfiles) shows how the driver resolves dependencies, detects cycles and handles stale locks. For versioned dependencies, set `registry` in the root manifest. The [registry guide](docs/registry.md) covers the directory layout, version ranges, SHA-256 verification and `--locked --offline` builds.

For a complete application, try [readings](docs/samples/readings). It fetches a JSON document over HTTP or HTTPS, validates three readings and uses a local library to compute their mean with `Vec[f64]`.

### Static analysis

```bash
larc check examples/main.larp
```

Use `--lib` to check a module without an entry point.

```bash
larc check examples/modules/ratio.larp --lib
```

### Reading diagnostics

A successful `larc check` is silent and returns zero. The checker reads the module graph without writing build artifacts or invoking the linker. Try `larc check tests/negative/E301.larp` to see a type error.

```text
tests/negative/E301.larp:1:27: E301 type mismatch (expected bool, found i64)
task main() -> i64 { when 42 { give 0; } give 1; }
                          ^
hint: match the expression type to the expected type
```

Here `when` expects a boolean. Replacing `42` with `42 > 0` makes the example valid. For composite types, E301 includes the type arguments and array lengths, for example `expected Box[[i64; 2]], found Box[[bool; 2]]`. The renderer abbreviates deeply nested types with `...`.

The [LarProg diagnostic renderer](bootstrap/diagnostics.larp) uses the source text loaded for the current compilation. The driver writes errors to standard error and returns 1. Lines and UTF-8 byte columns start at one. For an error in a dependency the path and position refer to that module. The caret preserves tabs and counts Unicode scalars, so a terminal can display it off by a column for wide or combining characters.

```bash
larc check examples/modules/main.larp --compiler=larprog
larc check examples/modules/main.larp --compiler=c
larc check examples/freestanding.larp --freestanding
```

### Native compilation

```bash
larc build examples/main.larp -O3
```

### Compilation and execution

```bash
larc run examples/main.larp -O2
```

### Passing program arguments

Arguments following `--` are passed to the compiled program.

```bash
larc run examples/source.larp -- examples/main.larp
```

### Intermediate representation and assembly

```bash
larc build examples/main.larp -O3 --emit-ir --emit-asm
```

This command generates the executable together with LLVM IR and assembly output.

These artifacts can be inspected for compiler debugging, optimization analysis, and machine-code verification.

### Object file generation

```bash
larc build examples/ffi.larp --emit-obj
```

Object files can be used to integrate exported LarProg functions into external native software.

### Source formatting

```bash
larc fmt examples/main.larp
```

The formatter writes its result to standard output.

### Build artifact behavior

The `build` command replaces an executable with the corresponding name in the current working directory.

The `run` command uses a temporary executable.

Toolchain paths and standard library source paths are established during CMake configuration. If the repository is moved to another directory, the compiler should be rebuilt.

## Optimization and Performance

Performance is one of the primary engineering objectives of LarProg.

The compilation model is designed around ahead-of-time native code generation, explicit resource management, and the optimization capabilities provided by LLVM.

### Optimization levels

| Flag | Purpose |
|---|---|
| `-O0` | Disable optimization (default) |
| `-O1` | Enable basic optimization |
| `-O2` | Enable a broader set of optimizations |
| `-O3` | Prioritize aggressive optimization |
| `-Os` | Optimize for executable size |

For example, build the main program at `-O3`.

```bash
larc build examples/main.larp -O3
```

### Performance objectives

The project tracks the following performance goals.

- Low runtime overhead.
- Efficient native machine-code generation.
- Minimal unnecessary memory copying.
- Predictable resource-management behavior.
- Efficient execution of numerical algorithms.
- Competitive performance in systems-oriented workloads.

Actual performance depends on the workload, optimization level, compiler implementation, target platform, and generated machine code.

### Automatic loop vectorization

The self-hosted compiler recognizes common i64 loops at `-O2` and `-O3`. Ordinary array, heap and slice code can use SIMD without importing a library.

```larp
task scale(values: mut []i64, factor: i64) -> i64 {
    vary i = 0;
    cycle i < len(values) {
        values[i] <- values[i] * factor + i;
        i <- i + 1;
    }
    give i;
}
```

For eligible updates and sums, the compiler checks bounds and potential overlap before processing four elements at a time. The original loop handles the tail. It also handles inputs that fail the runtime checks. For repeated passes, the compiler can combine independent affine updates when no intermediate value is observable.

Use `larc build file.larp -O3 --emit-ir --emit-asm` to inspect the output. Add `--no-vectorize` for a control build with the same LLVM optimization level. See [eligibility and safety checks](bootstrap/LLVM.md#automatic-loop-vectorization).

#### Choosing a block size

For direct sums, the compiler uses four independent vector accumulators when the checked range reaches 64 elements. Each block consumes 16 elements. Smaller ranges keep the four-lane loop or the scalar path. The same block strategy is available in `std.simd::sum` and `std.simd::add_scalar`. The [size benchmark](benchmarks/sizes.py) measures time inside the program across the thresholds.

```bash
python benchmarks/sizes.py build/native/compiler/larc --sizes 11 12 63 64 65 4096 4194304
```

`simd::dot(xs, ys)` returns `Result[i64, text]`. Equal-length slices may overlap. Two empty slices yield zero. Different lengths return an error before any multiplication. Arithmetic wraps modulo 2⁶⁴.

For two indexed inputs, the compiler groups additions and subtractions into 16-element blocks on long ranges. Direct i64 products use four independent scalar operations so the target can select multiply-add instructions. Run `python benchmarks/sizes.py build/native/compiler/larc --dot` to compare a plain loop, a control build and the library implementation. See [measurements across three platforms](benchmarks/results/paired-sparse.md).

#### Automatic array storage

The self-hosted compiler can change storage for a zero-initialized local i64 heap without changing the source. Use ordinary indexing and `len`.

```larp
task main() -> i64 {
    vary samples = heap(16777216);
    samples[12] <- 7;
    samples[16777215] <- 42;
    show samples[13];
    show samples[16777215];
    samples[12] <- 0;
    give 0;
}
```

Untouched regions read as zero. Each 256-element block starts empty, stores just the nonzero values, switches to dense storage at 128 entries and packs again at 48. Clearing its last value releases the block. The two thresholds prevent repeated conversions near one boundary.

The compiler keeps contiguous storage for fixed arrays, slices, moves, explicit initializers, other element types and recognized linear fills. Small heaps below 4,096 elements stay dense. For a recognized full-range fill with a stride parameter, the runtime also starts dense at stride one or two. The C seed keeps contiguous storage. See the [selection rules](bootstrap/LLVM.md#adaptive-heap-storage) and [time and memory measurements](benchmarks/results/adaptive-storage.md).

#### Sparse buffers with a fixed budget

Use [std.sparse](std/sparse.larp) when the application needs a hard limit on the number of nonzero entries. The [example](examples/sparse.larp) addresses one billion positions with a budget of 128 nonzero entries. Its backing array holds 129 slots, including the header, for 2,064 bytes of payload.

```bash
larc run examples/sparse.larp -O3
python benchmarks/sparse.py build/native/compiler/larc
```

Allocate `heap[sparse::Slot](capacity + 1)`, then call `sparse::init(edit(cells), length)`. Keep the entire initialized slice together. `get` returns zero for missing entries. `set` returns the previous value, and storing zero frees a slot for reuse. An out-of-range index or an insertion beyond capacity returns an error. For contiguous access or a high fraction of nonzero values, use a regular array or heap buffer.

#### Large buffers on ARM64

On Linux ARM64 with 4 KiB pages, the runtime asks the kernel to consider transparent huge pages for heap buffers of at least 8 MiB. Only complete, aligned 2 MiB regions inside the allocation receive the hint. The kernel can ignore it. Set `LARPROG_THP=0` to skip this hint. The runtime keeps the usual allocator and zero-initialization semantics.

In the [first paired ARM64 run](benchmarks/results/arm64-pages.md), the 32 MiB strided scan took 14.297 ms with the hint and 32.481 ms without it. Median minor page faults dropped from 8,262 to 597. Peak resident memory was 33.176 MiB and 33.117 MiB respectively. The effect depends on kernel policy and available memory.

#### Repeated array passes

The [Windows](benchmarks/results/auto-paired.md) and [Linux](benchmarks/results/auto-linux.md) runs below measured 64 passes over 524,291 elements. Times are medians of 21 process launches, in milliseconds. LP-base uses the same source with `-O3 --no-vectorize`.

| Platform | Workload | LarProg | LP-base | Rust | Goose |
| --- | --- | ---: | ---: | ---: | ---: |
| Linux x64 | Update | 3.442 | 8.691 | 8.582 | 9.321 |
| Linux x64 | Sum | 2.658 | 8.397 | 7.929 | 9.883 |
| Windows x64 | Update | 16.773 | 27.037 | 26.325 | 24.485 |
| Windows x64 | Sum | 17.010 | 30.073 | 29.919 | 25.619 |

Both programs allow the compiler to combine 64 passes over the vector prefix into one. This substantially reduces memory traffic. The [earlier SIMD-only run](benchmarks/results/auto-unfused.md) showed mixed results.

#### Strided access and ARM64

The earlier Linux strided array case took 4.031 ms with the pass enabled versus 3.478 ms with it disabled. The compiler now aligns large functions containing loops and uses trip-count thresholds that account for reduction and overlap checks. The runner also balances execution order. In the follow-up, the difference between LP and LP-base was smaller than the median absolute deviation on both x86-64 hosts.

| 4 MiB strided array | Runs | LarProg (ms) | LP-base (ms) | Rust (ms) | Goose (ms) |
|---|---:|---:|---:|---:|---:|
| [Linux x86-64](benchmarks/results/loops-linux.md) | 40 | 3.424 | 3.388 | 4.932 | 5.795 |
| [Windows x86-64](benchmarks/results/loops-windows.md) | 40 | 7.436 | 7.630 | 8.859 | 8.048 |
| [Linux ARM64](benchmarks/results/loops-arm64.md) | 30 | 3.726 | 3.758 | 4.996 | — |

The native ARM64 series included LarProg, its control build and Rust. Rust led on the 32 MiB strided array by about 2%. Compare implementations within each row. Changes in host and scheduling prevent attributing the entire improvement to alignment.

### Benchmarks

Compare LarProg with Goose, C, Rust, Zig and Go across nine default workloads or all twelve with `--all-cases`. The [runner](benchmarks/run.py) records elapsed time, CPU time, peak resident memory, build time and executable size.

The [Linux x64](benchmarks/results/suite-linux.md) and [Windows x64](benchmarks/results/suite-windows.md) runs at `4042b29` compared LarProg, Rust, Go and Goose. LarProg recorded the lowest median for all 11 computation cases on both hosts. Goose had a slightly lower Windows startup median, within the observed variation. Go rebuilt the suite faster on Linux. Compiler optimizations change the work performed, particularly for [recursive calls](bootstrap/LLVM.md#branching-recursion). These measurements apply to the programs and hosts shown.

```bash
larc build benchmarks/suite.larp -O3 --profile
python benchmarks/run.py build/native/compiler/larc LP Rust Go Goose --all-cases --runs 12 --build-runs 4 --output build/languages.json
python benchmarks/run.py build/native/compiler/larc --profile --output build/current.json
```

The `--profile` option on `larc check`, `build`, `run` and `fmt` writes phase timings to stderr in microseconds. The runner profiles the compiler separately from its timed workload runs.

In the [nine-case Windows run](benchmarks/results/windows-array-suite.md), the geometric mean of LP / Rust was 0.752× for wall time and 0.978× for peak memory. LP / Goose measured 0.747× and 0.993× respectively. These ratios exclude startup. Rust recorded slightly lower medians for Fibonacci and text. Results apply to these programs, inputs and machines.

The [Windows](benchmarks/results/windows-stride.md) and [Linux](benchmarks/results/linux-stride.md) array measurements include initialization, strided reads, a weighted checksum and process startup. LP uses `simd::fill_cycle` and two wrapping cursors. Rust and Goose compute indices with remainder. The order of reads and expected results are identical. See the [methodology](benchmarks/README.md) and [vector lowering](bootstrap/LLVM.md#cpu-vectors-and-circular-indexing).

The [extended ASCII run](benchmarks/results/windows-long.json) increased the iteration count from 1.5 million to 15 million. Across 21 samples the median was 94.4 ms for LP and 117.0 ms for Goose. This test exercises cyclic ASCII indexing and integer arithmetic. It does not measure multibyte Unicode decoding.

Generate a Markdown summary for any run or compare matching runs and export all changes as JSON.

```bash
python benchmarks/report.py build/current.json --baseline build/baseline.json --output build/report.md --json build/changes.json --fail-on-regression
```

The optional regression gate uses a 10% threshold and a noise check based on the median absolute deviation. Compare measurements taken on the same host. Single build times are informational.

See the [benchmark documentation](benchmarks/README.md).

No universal performance advantage over other programming languages is currently claimed.

## Freestanding Compilation

The stage 2 compiler can emit a standalone program for all three targets. It generates `lp_start` and the driver links [the minimal runtime](runtime/freestanding.c) without the C runtime. On Windows the executable imports Kernel32. On Linux it uses system calls directly.

```bash
larc run examples/freestanding.larp --freestanding -O2
larc build examples/freestanding.larp --freestanding --emit-ir
```

Use Zig for cross-compilation. For example, build the Linux binary from a Windows host using a shell that supports the following command.

```bash
larc build examples/freestanding.larp --freestanding --target x86_64-linux
```

The freestanding example uses a subset of the language.

- Static data.
- Supported computational operations.
- Program output.
- Native execution without the standard CRT.

The compiler rejects external imports (E387), dynamic allocation (E388), input (E389) and runtime text concatenation or slicing (E390). Constant text concatenation is folded before these checks. Arguments after `--`, extra link inputs and object output require a hosted build.

Freestanding mode currently requires a supported operating system. It does not provide complete bare-metal execution or standalone operating system kernel support.

See the [freestanding specification](docs/specification/README.md#freestanding).

## C Interoperability

LarProg supports interoperability with existing C code through its foreign function interface.

The FFI provides mechanisms for importing external functions, exporting compatible functions, and linking additional native code.

```bash
larc run examples/ffi.larp --link examples/ffi.c
```

Use `unsafe` for foreign calls, address-taking and pointer dereferences. The [C interoperability guide](docs/application-development.md#c-interoperability) covers `*T`, `*void`, `f32`, `f64` and records passed by address or by value. The [record ABI test](tests/integration/record_abi.py) calls C from LarProg and LarProg from C with padded, floating-point and mixed layouts.

FFI operations remain subject to external ABI requirements and the correctness of the linked implementation.

The two sides of the interface are available together.

- [LarProg FFI example](examples/ffi.larp)
- [External C implementation](examples/ffi.c)

## Concurrency and Networking

LarProg provides foundational functionality for concurrent and network-oriented applications.

### Native threads

The threading implementation supports native execution threads and retrieval of thread results.

Collect a worker's result once with `thread::join` or wrap its handle in a [future](std/ASYNC.md) and use `async::poll` and `async::await`.

For asynchronous I/O, [`std.aio`](std/AIO.md) schedules file operations and HTTP(S) requests on up to four workers. TCP receives use socket readiness. The [two-file example](examples/aio.larp) submits both reads before waiting and handles partial submission failure.

```sh
printf 'README.md\nLICENSE\n' | larc run examples/aio.larp -O3
```

See [`examples/threads.larp`](examples/threads.larp).

### Synchronization

Mutex-based synchronization allows supported shared resources to be coordinated between execution threads.

Mutex resources must be released explicitly.

See [`examples/sync.larp`](examples/sync.larp).

### Networking

Use [std.net](std/NETWORK.md) for DNS, TCP and UDP over IPv4 or IPv6. Close sockets explicitly. [std.http](examples/http_get.larp) supports GET, [JSON POST](examples/http_post.larp), PUT, PATCH and DELETE using WinHTTP on Windows or libcurl on Linux. It validates HTTPS certificates and returns the status and a UTF-8 body up to 4 MiB. Redirects are returned to the caller.

## Self-Hosting

CMake uses the C17 seed to compile the first stage from LarProg sources. It emits LLVM IR for its own source graph. After linking that IR, the resulting executable can compile the same sources again. The [bootstrap test](tests/integration/llvm.py) requires identical IR on the second pass.

```mermaid
flowchart LR
    A[C17 larc] --> B[Build bootstrap/check.larp]
    B --> C[Load and parse modules]
    C --> D[Resolve symbols]
    D --> E[Check types and ownership]
    E --> F[Lower checked AST]
    F --> G[Typed MIR]
    G --> H[LLVM IR]
    H --> I[Zig or Clang plus C runtime]
    I --> J[Stage 2 compiler]
    J --> M[larc check, build and run]
    J --> K[Compile the same source graph]
    K --> L[Compare LLVM IR]
    H --> L
```

| Pass | Source | Inspect |
|---|---|---|
| Tokenization | [lexer](bootstrap/lexer.larp) | UTF-8 byte spans and token kinds |
| Parsing | [parser](bootstrap/parser.larp), [AST](bootstrap/ast.larp) | Postorder nodes and child links |
| Module loading | [modules](bootstrap/modules.larp) | Imported declarations and file boundaries |
| Name resolution | [symbols](bootstrap/symbols.larp), [semantic](bootstrap/semantic.larp) | Scope, declaration IDs and reachable exits |
| Validation | [types](bootstrap/types.larp), [ownership](bootstrap/ownership.larp) | Interned types, borrows and owner states |
| Constants | [evaluator](bootstrap/constants.larp) | UTF-8 bytes, scalar counts, integer arithmetic and comparisons |
| Generics | [specialization](bootstrap/specialize.larp) | Concrete types and deduplicated task instances |
| LLVM | [backend](bootstrap/llvm.larp) | Function signatures, ABI wrappers, typed operations and runtime calls |
| MIR | [instructions](bootstrap/mir.larp), [lowering](bootstrap/lower.larp) | Temporaries, control flow and cleanup |

### Running the bootstrap frontend

From the repository root, use the PowerShell variable defined in [Getting Started](#windows). The first `--` separates compiler options from the arguments to each tool.

```powershell
& $larc run bootstrap/parse.larp -O2 -- examples/main.larp --ast
& $larc run bootstrap/load.larp -O2 -- examples/modules/main.larp
& $larc run bootstrap/check.larp -O2 -- examples/main.larp --symbols
& $larc run bootstrap/check.larp -O2 -- bootstrap/check.larp
```

The symbol dump stops after indexing declarations. The last command checks the frontend itself and prints the number of declarations. For a module without `main`, add `--lib` after the module path. To run from outside the repository, supply `--std DIR` with the path to [std](std/).

### Inspecting bootstrap MIR

Build the checker once to examine several programs. Run these commands from the repository root so the checker can find the standard library.

**PowerShell**

```powershell
& $larc build bootstrap/check.larp -O2
.\check.exe examples/result.larp --mir > build/result.mir
Get-Content build/result.mir -First 9
.\check.exe bootstrap/check.larp --mir > build/self.mir
```

**Bash**

```bash
"$larc" build bootstrap/check.larp -O2
./check examples/result.larp --mir > build/result.mir
head -n 9 build/result.mir
./check bootstrap/check.larp --mir > build/self.mir
```

A successful dump starts with `LPMIR1` and an instruction count. Each instruction occupies seven lines. The first nine lines therefore contain the header and the first instruction. [The format guide](bootstrap/MIR.md) describes operands, type IDs, argument lists and label targets.

In [`valid`](examples/result.larp), the expression `divide(84, d)?` changes the success type from `i64` to `bool` across a function boundary. The checker generates the following control flow. Labels and temporary names are abbreviated here.

```text
             call divide(84, d)
                     |
             case.tag == 0
              /          \
           yes            no
            |              |
        unpack Ok      unpack Err
        compare 42     pack Err
        pack Ok            |
            |              |
     release scratch   release scratch
            |              |
          return         return
```

By default the standalone bootstrap tool reports a failure as three lines containing the path, numeric error code and zero-based byte offset. Pass `--diagnostics` to request the same human-readable format as `larc check`. It exits with status 1 before writing any MIR. An invalid command line returns 2.

### Generating LLVM IR in LarProg

The `--llvm` flag belongs to the bootstrap executable. Its output is a textual LLVM module. The commands below use the `check` executable built above. They link the hosted runtime and run the [generics example](examples/generics.larp).

**PowerShell 7**

```powershell
.\check.exe examples/generics.larp --llvm > build/generics.ll
zig cc build/generics.ll std/string.c std/io.c std/mem.c std/platform.c runtime/fault.c -o build/generics.exe
.\build\generics.exe
```

**Bash**

```bash
./check examples/generics.larp --llvm > build/generics.ll
zig cc build/generics.ll std/string.c std/io.c std/mem.c std/platform.c runtime/fault.c -o build/generics
./build/generics
```

The program prints `score`, `42`, `LP` and `1` on separate lines. Each distinct call to `wrap[T]` selects a concrete function. A repeated call with the same type reuses that function. The [backend guide](bootstrap/LLVM.md) explains how to rebuild the compiler, compare both stages and link programs using additional runtime modules.

The compiler itself runs in a hosted environment. Its output can use either the hosted runtime or the freestanding runtime. The initial bootstrap needs C17. Subsequent self-builds still require the external LLVM toolchain.

## Examples

The repository includes examples covering the primary language constructs and supported system capabilities.

| Category | Examples |
|---|---|
| Basic programs | [Main](examples/main.larp) |
| Native execution | [Freestanding](examples/freestanding.larp) |
| Constants | [Compile-time constants](examples/constants.larp) |
| Generics | [Generic constructs](examples/generics.larp) |
| Modules | [Multi-module application](examples/modules/main.larp) |
| Algebraic types | [Choice types](examples/choice.larp) |
| Pattern matching | [Match statements](examples/match.larp) |
| Error handling | [Result types](examples/result.larp) |
| Ownership | [Control-flow branches](examples/branches.larp) |
| Mutable access | [Edit and slices](examples/edit.larp) |
| Memory allocation | [Typed memory](examples/typed_memory.larp) |
| Text processing | [UTF-8 text](examples/text.larp) |
| File processing | [Source reader](examples/source.larp) |
| Interoperability | [C FFI](examples/ffi.larp) |
| Concurrency | [Native threads](examples/threads.larp) |
| Synchronization | [Mutexes](examples/sync.larp) |
| Networking | [TCP communication](examples/network.larp) |

### Multi-module application

The multi-module example demonstrates dependency resolution, function calls across source files, input processing, pattern matching, and error propagation.

**PowerShell**

```powershell
"2" | & $larc run examples/modules/main.larp
```

**Bash**

```bash
echo 2 | "$larc" run examples/modules/main.larp
```

Both commands print the same result.

```text
score
43
```

Providing zero as input demonstrates the error-handling path.

```text
zero denominator
```

## Testing and Quality Assurance

Compiler correctness is a fundamental development priority.

LarProg maintains automated tests covering supported language behavior, compiler diagnostics, memory-analysis rules, integration scenarios, and bootstrap consistency.

### Automated testing

Use CTest to print failure details.

```bash
ctest --test-dir build/native --output-on-failure
```

The compiler also provides a test command for its own build directory.

```bash
larc test
```

### Ownership regression tests

Dedicated memory tests verify that known invalid ownership operations are rejected.

These tests help prevent regressions in resource-state tracking and control-flow-sensitive analysis.

### Bootstrap consistency

The [analysis tests](tests/integration/analysis.py) compare error codes with the native compiler. The [MIR tests](tests/integration/mir.py) check instruction references, branch targets and terminators across examples, library modules and bootstrap sources. A small test interpreter runs two fixtures and compares their output with `larc run`. It also tracks allocations to detect duplicate or missing releases.

The [differential suite](tests/integration/differential.py) invokes both implementations explicitly. It compares acceptance of the source corpus, diagnostic codes and source locations on negative fixtures, and the output and exit status of compiled programs. Both checkers also run the [malformed input corpus](tests/fuzz/smoke.py).

Run the frontend and differential checks after rebuilding the compiler. Substitute `build/local` for `build/native` when using the Windows build script.

```bash
ctest --test-dir build/native -R 'bootstrap/(analysis|mir|llvm|selfhost|stage4)|integration/differential' --output-on-failure
```

### Troubleshooting

| Symptom | What to check |
|---|---|
| `larc` cannot be found | Use the full path from the build instructions or add its directory to `PATH` |
| The checker cannot resolve `std` | Run from the repository root or pass `--std` to the checker |
| A standalone library fails entry-point validation | Use `check FILE --lib` |
| A read fails with E411 | Check whether a previous branch moved or freed the owner |
| A saved dump starts with a path | Inspect the next two lines for the diagnostic code and offset |
| The compiler refers to an old checkout | Configure a fresh build directory after moving the repository |

### Sanitizer-assisted development

AddressSanitizer and UndefinedBehaviorSanitizer can be enabled for supported compiler build targets.

These tools assist in detecting memory errors and undefined behavior within the compiler implementation.

### Continuous integration

Automated workflows are maintained through GitHub Actions.

Build and test results are available on the [CI dashboard](https://github.com/Myrmix456/LarProg/actions/workflows/test.yml).

Passing tests provide evidence of correctness for covered behavior but do not constitute a formal proof of compiler correctness or memory safety.

## Repository Structure

```text
LarProg/
├── compiler/          # Primary compiler implementation
├── bootstrap/         # Compiler and LLVM emitter in LarProg
├── std/               # Standard library
├── examples/          # Language and system programming examples
├── tests/             # Automated and regression tests
├── benchmarks/        # Performance evaluation
├── scripts/           # Build and development scripts
├── docs/
│   ├── architecture/  # Compiler architecture documentation
│   ├── grammar/       # Formal language grammar
│   └── specification/ # Language specification
├── CMakeLists.txt     # Build configuration
├── ROADMAP.md         # Development roadmap
├── CHANGELOG.md       # Version history
├── LICENSE            # MIT license
└── README.md          # Project documentation
```

## Current Limitations

LarProg remains under active experimental development.

The default compiler grows its source, module, token and syntax arenas on demand.
The ceilings below are safety limits. Available memory and program complexity can
limit a build sooner. The C17 seed retains the original 128 files, 1 MiB and
98,304 total tokens for bootstrapping.

Use `larc build --incremental --profile` in a trusted project to cache checked
LLVM IR and native objects under `.lar-cache/`. The driver verifies the contents
of each imported source before reusing IR. An edit triggers analysis of the
whole graph. Identical IR can still reuse a native object. Linking runs again
so edits to external libraries take effect. Delete the cache after changing
the toolchain in place or switching build environments.

| Component | Current limitation |
|---|---|
| Module graph | Up to 16,384 source files |
| Source data | Up to 64 MiB per graph including one separator per file |
| Token stream | Up to 4,194,304 slots including one end marker per file |
| Diagnostics | Source offsets are measured in bytes |
| Hosted targets | Windows x86-64, Linux x86-64 and ARM64 |
| Cross-compilation | [Standalone WebAssembly and object files](docs/toolchain.md#cross-compilation) for macOS, iOS, Android, Windows ARM64 and Linux RISC-V. Scalar C ABI for these objects. Linux RV64 also supports static freestanding executables |
| GPU | [OpenCL vector operations](examples/gpu.larp) for i64 slices, with CPU fallback when a device is unavailable |
| Networking | Asynchronous TCP byte reads and HTTP(S) requests via `std.aio`. HTTP bodies are UTF-8 text up to 4 MiB |
| Thread management | Four pooled workers for `async::spawn`, dedicated threads for `thread::spawn`. Collect each result once. [Channels and futures](std/ASYNC.md) |
| Collections | Fixed capacity with `edit` or automatic growth with `grow`. [Custom key maps](std/keyed.larp) use typed hash and equality callbacks |
| Closures | Up to 31 arguments. Captures cannot include raw pointers, heap owners or borrowed views |
| Asynchronous I/O | Dynamically allocated operations, four file and HTTP workers, TCP readiness via IOCP or epoll. Cancellation cannot undo writes |
| Resource management | Explicit closure of sockets and mutexes |
| Freestanding mode | Restricted functionality on supported operating systems |
| Self-hosting | Initial build with C17, hosted C runtime and external LLVM toolchain |
| API stability | No stable compatibility guarantees |

The language specification and implementation may evolve substantially before the first stable release.

## Measured performance

The [Windows x64](benchmarks/results/fe24a05-windows.md) and [Linux x64](benchmarks/results/fe24a05-linux.md) reports for [fe24a05](https://github.com/Myrmix456/LarProg/commit/fe24a05) compare 12 workloads with Rust, Go and Goose. They include startup, process CPU time, peak memory and repeat builds. Each program must return the expected result. The suite measures whole programs, including library algorithms and compiler optimizations such as memoization. Results depend on the machine, compiler and input.

## Development Roadmap

LarProg is being developed incrementally, with emphasis on compiler correctness, language consistency, performance, and architectural independence.

### Current development stage — 0.5.0

The compiler currently supports the following features.

- [x] Native compiler implemented in C17.
- [x] Lexer and parser.
- [x] Static type checking.
- [x] Module resolution.
- [x] Generic language constructs.
- [x] Ownership analysis.
- [x] Custom MIR.
- [x] LLVM IR generation.
- [x] Native Windows and Linux compilation.
- [x] Standard library foundations.
- [x] C interoperability.
- [x] Native threads and synchronization.
- [x] DNS, TCP, UDP and HTTP/HTTPS requests with bodies.
- [x] Numeric and character types, structural trait bounds, closures and by-value C records.
- [x] Local and registry package graphs, lockfiles, interactive sessions and application libraries.
- [x] Restricted freestanding compilation.
- [x] Bootstrap parser written in LarProg.
- [x] Bootstrap module loader.
- [x] Bootstrap semantic analyzer.
- [x] Analysis of the bootstrap frontend's own source code.
- [x] Typed MIR generation in LarProg, including the frontend's own module graph.
- [x] Concrete generic instances and scalar constant evaluation in LarProg.
- [x] LLVM IR generation in LarProg and a repeatable compiler rebuild.
- [x] Stage 2 as the default compiler for `larc check`, `larc fmt`, `larc build` and `larc run`.
- [x] LarProg command driver and two successive self-builds with matching binaries, LLVM IR and test results.
- [x] Stage 4 verification across independent source and build directories on Linux and Windows CI.
- [x] Checked cross-language benchmarks, compiler phase profiling and regression reports.
- [x] Source diagnostics in LarProg and differential tests against the C reference.
- [x] Freestanding LLVM output for Windows x86-64 and Linux x86-64 and ARM64.
- [x] Dynamic frontend arenas, last-use checks for local views and incremental reuse of checked IR and native objects.
- [x] [ThinLTO, Clang PGO and native CPU tuning](docs/toolchain.md#cpu-optimization-and-profiling).
- [x] [Worker pools and channels](std/ASYNC.md), IOCP and epoll for asynchronous TCP reads.
- [x] Local and remote registry publication with immutable package versions.
- [x] Language server, VS Code extension, API docs, lint, line debugging and coverage.

### Proposed next development stages

- [ ] Track borrows across calls and verify shared resource access across workers.
- [ ] Expand differential tests between the LarProg and C implementations.
- [ ] Expand standard library coverage.
- [ ] Improve compiler diagnostics.
- [ ] Extend compiler optimization capabilities.
- [ ] Cache checked modules independently and invalidate dependent interfaces on change.
- [ ] Expand automated and regression testing.
- [ ] Add semantic workspace indexing, local variable inspection and multi-file debugging.
- [ ] Test linked applications on more operating systems and architectures.
- [ ] Stabilize the language specification.
- [ ] Establish compatibility guarantees.
- [ ] Prepare the first stable release.

These objectives represent the intended direction of development rather than guaranteed release commitments.

The authoritative development plan is maintained in [`ROADMAP.md`](ROADMAP.md).
The [implementation tracker](docs/progress.md) links each workstream to regression tests and lists the remaining release criteria.

## Documentation

| Resource | Description |
|---|---|
| [Language Specification](docs/specification/README.md) | Syntax, semantics, and language behavior |
| [Formal Grammar](docs/grammar/0.5.ebnf) | EBNF grammar for LarProg 0.5 |
| [Compiler Architecture](docs/architecture/README.md) | Internal compiler design |
| [Standard Library](std/README.md) | Standard library modules and APIs |
| [LLVM backend](bootstrap/LLVM.md) | Building the second stage and linking generated modules |
| [MIR format](bootstrap/MIR.md) | Bootstrap instruction and operand reference |
| [Bootstrap Documentation](bootstrap/README.md) | Self-hosting infrastructure |
| [Examples](examples/) | Practical language examples |
| [Test Suite](tests/) | Compiler and language validation |
| [Benchmarks](benchmarks/README.md) | Performance evaluation |
| [Roadmap](ROADMAP.md) | Planned development |
| [Changelog](CHANGELOG.md) | Version history |
| [Continuous Integration](https://github.com/Myrmix456/LarProg/actions/workflows/test.yml) | Automated build and test results |

## Contributing

LarProg is an open-source project. Technical feedback, reproducible bug reports, implementation improvements, and documentation contributions are welcome.

Contributions are welcome in these areas.

- Compiler correctness.
- Ownership and memory analysis.
- Language specification improvements.
- Bootstrap compiler development.
- Standard library implementation.
- Compiler optimization.
- Cross-platform compatibility.
- Automated testing.
- Performance benchmarking.
- Developer tooling and documentation.

When submitting a bug report, include the compiler version, target platform, relevant build configuration, a minimal reproducible source file, and the expected and actual behavior.

Contributions should preserve existing language semantics unless a semantic change is explicitly proposed and documented.

Changes affecting compiler behavior should include appropriate regression tests whenever possible.

## License

LarProg is distributed under the **MIT License**.

The license permits use, modification, distribution, and integration into other software, subject to its terms.

See the [LICENSE](LICENSE) file for the complete license text.

Copyright © 2026 Myrmix456.

---

**LarProg — native execution, explicit control, independent language design.**

The LarProg compiler builds its own second stage with LLVM.
