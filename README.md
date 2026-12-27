# LarProg

**A statically typed, native programming language designed for performance, explicit memory control, and systems programming.**

![Version](https://img.shields.io/badge/version-0.5.0-blue)
![Status](https://img.shields.io/badge/status-experimental-orange)
![Compiler](https://img.shields.io/badge/compiler-C17-blue)
![Backend](https://img.shields.io/badge/backend-LLVM-654FF0)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20Linux-lightgrey)
![Architecture](https://img.shields.io/badge/architecture-x86__64-blue)
![License](https://img.shields.io/badge/license-MIT-green)
[![CI](https://github.com/Myrmix456/LarProg/actions/workflows/test.yml/badge.svg)](https://github.com/Myrmix456/LarProg/actions/workflows/test.yml)

LarProg is an experimental general-purpose programming language that combines low-level control with expressive syntax, static typing, ownership-based memory analysis, and a modern native compilation pipeline.

The LarProg compiler, `larc`, performs lexical, syntactic, and semantic analysis, verifies memory ownership rules, lowers programs into a custom intermediate representation (MIR), and generates native machine code through LLVM.

Compiled programs execute directly on the target platform without requiring a virtual machine, interpreter, or garbage collector.

[Getting Started](#getting-started) · [Language Features](#language-features) · [Architecture](#compiler-architecture) · [Specification](docs/specification/README.md) · [Standard Library](std/README.md) · [Roadmap](ROADMAP.md)

---

## Table of Contents

- [Overview](#overview)
- [Design Philosophy](#design-philosophy)
- [Language Features](#language-features)
- [Hello, LarProg](#hello-larprog)
- [Compiler Architecture](#compiler-architecture)
- [Type System](#type-system)
- [Memory Management](#memory-management)
- [Error Handling](#error-handling)
- [Standard Library](#standard-library)
- [Platform Support](#platform-support)
- [Getting Started](#getting-started)
- [Compiler Interface](#compiler-interface)
- [Optimization and Performance](#optimization-and-performance)
- [Freestanding Compilation](#freestanding-compilation)
- [C Interoperability](#c-interoperability)
- [Concurrency and Networking](#concurrency-and-networking)
- [Self-Hosting](#self-hosting)
- [Examples](#examples)
- [Testing and Quality Assurance](#testing-and-quality-assurance)
- [Repository Structure](#repository-structure)
- [Current Limitations](#current-limitations)
- [Development Roadmap](#development-roadmap)
- [Documentation](#documentation)
- [Contributing](#contributing)
- [License](#license)

## Overview

LarProg is being developed as an independent programming language and compiler ecosystem for native software development.

The project focuses on workloads where execution efficiency, resource management, predictable behavior, and direct access to underlying system capabilities are important.

Potential application domains include:

- Systems programming and low-level software.
- Native command-line applications.
- Performance-sensitive computational workloads.
- Networking applications and services.
- Development tools and compilers.
- Native libraries and system utilities.
- Resource-constrained software.
- Operating system components as a long-term development direction.

Rather than reproducing the syntax and semantics of an existing language, LarProg develops its own language constructs, ownership rules, intermediate representation, compiler infrastructure, and standard library.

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

The long-term objective is to implement the compiler in LarProg itself, gradually reducing its dependency on the original C implementation.

## Language Features

| Feature | Description |
|---|---|
| Static typing | Compile-time verification of types and expressions |
| Native compilation | Ahead-of-time machine-code generation through LLVM |
| Custom MIR | Dedicated intermediate representation for compiler lowering |
| Ownership analysis | Compile-time validation of supported ownership operations |
| Mutable access | Exclusive access through `edit` |
| Generics | Parameterized functions and record types |
| Constants | Compile-time constant evaluation |
| Choice types | Algebraic variants with associated payloads |
| Pattern matching | Structured and exhaustive variant analysis |
| Error propagation | Explicit result handling through the `?` operator |
| Slices | Access to contiguous memory without unnecessary copying |
| Typed memory | Heap allocations, arenas, and memory pools |
| Modules | Multi-file programs and namespace-based imports |
| UTF-8 text | Text processing with byte and character-length operations |
| C interoperability | Foreign function imports and exports |
| Concurrency | Native threads and synchronization primitives |
| Networking | Blocking TCP/IPv4 communication |
| Freestanding mode | Restricted native compilation without the standard CRT |
| Code formatting | Built-in source-code formatter |
| Cross-compilation | Windows and Linux x86-64 targets through Zig |

## Hello, LarProg

The following example demonstrates several fundamental language constructs:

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

Output:

```text
LarProg
42
```

This program demonstrates:

- Standard library imports through `use`.
- Function declarations through `task`.
- Mutable bindings through `vary`.
- Immutable bindings through `bind`.
- Explicit mutable access through `edit`.
- Generic function specialization.
- Non-copying array slices.
- Native output through `show`.
- Explicit function returns through `give`.

The `reverse` function receives exclusive mutable access to the array. Once the operation completes, the same underlying memory is accessed through a slice and passed to `sum`.

No additional element copies are required for these operations.

The complete example is available in [`examples/freestanding.larp`](examples/freestanding.larp).

## Compiler Architecture

The primary LarProg compiler is implemented in **C17** and organized around a multi-stage compilation pipeline.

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

### Middle Intermediate Representation

LarProg uses a dedicated Middle Intermediate Representation, referred to as **MIR**.

MIR provides an intermediate abstraction between the analyzed source program and LLVM IR.

Maintaining an independent intermediate representation allows language-specific semantics to remain separated from backend-specific code generation.

### LLVM backend

The compiler lowers MIR into LLVM IR and delegates target-specific optimization and machine-code generation to the LLVM-based toolchain.

This architecture allows LarProg to benefit from an established compiler infrastructure while maintaining its own frontend, semantic rules, and intermediate representation.

### Linking

Generated object code is linked into native executables or emitted as object files for integration with external software.

Depending on the selected compilation mode, the toolchain may use Zig, Clang, system linkers, and platform-specific runtime components.

For additional implementation details, see the [compiler architecture documentation](docs/architecture/README.md).

## Type System

LarProg uses a static type system in which supported type relationships are verified during compilation.

The type system includes support for:

- Primitive numeric types.
- Boolean values.
- Arrays and slices.
- Record types.
- Generic functions and records.
- Choice types.
- Result-based error handling.
- Function signatures.
- Compile-time constants.
- Typed memory structures.

Generic constructs allow reusable algorithms to operate on multiple types while preserving static type information.

For example:

```text
bind count = seq::reverse[i64](edit(data));
```

The explicit type parameter `i64` specializes the generic operation for the corresponding integer type.

Detailed type semantics are defined in the [language specification](docs/specification/README.md).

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

LarProg includes support for multiple memory-management mechanisms:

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

Consider the following example:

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

One possible correction is to terminate the branch after releasing the resource:

```text
bind b = heap(1);

when read() == 1 {
    free(b);
    give 0;
}

give b[0];
```

Only the execution path on which the resource remains valid can reach the final access. This demonstrates the ownership check; complete resource cleanup remains the responsibility of the surrounding program.

See [`examples/branches.larp`](examples/branches.larp) for a complete example.

> LarProg's ownership model is under active development. Existing checks should not be interpreted as a formal guarantee that all possible memory-safety violations are prevented.

## Error Handling

LarProg supports explicit error representation through result types and structured variant handling.

The language provides:

- Result-based return values.
- Choice types with associated payloads.
- Pattern matching through `match`.
- Exhaustiveness validation.
- Error propagation through the `?` operator.

The `?` operator allows errors from nested operations to be propagated without introducing repetitive manual branching.

This approach makes error-handling paths visible within the program's control flow.

Relevant examples:

- [`examples/result.larp`](examples/result.larp)
- [`examples/choice.larp`](examples/choice.larp)
- [`examples/match.larp`](examples/match.larp)
- [`examples/modules/main.larp`](examples/modules/main.larp)

## Standard Library

The LarProg standard library provides foundational functionality for native application development.

Its implementation and public interfaces evolve alongside the language.

| Component | Functionality |
|---|---|
| Collections | Array and slice algorithms |
| Memory | Allocation and typed memory operations |
| Text | UTF-8 text processing |
| File I/O | Reading and processing files |
| Threads | Native thread execution |
| Synchronization | Mutex-based coordination |
| Networking | Blocking TCP/IPv4 communication |
| System interoperability | Access to supported native functionality |

The standard library is intended to provide reusable abstractions without requiring a managed execution environment.

For module-level documentation and supported APIs, see the [standard library reference](std/README.md).

## Platform Support

LarProg currently targets the x86-64 architecture.

| Target | Architecture | Target identifier |
|---|---|---|
| Windows | x86-64 | `x86_64-windows` |
| Linux | x86-64 | `x86_64-linux` |

Cross-compilation is available through the Zig-based toolchain.

Native compilation can also use Clang together with the appropriate system linker and C runtime.

Additional architectures and operating systems are potential future development targets but are not currently supported.

## Getting Started

### Prerequisites

The following tools are required or recommended for building LarProg:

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

Open PowerShell and execute:

```powershell
.\scripts\build.ps1
```

The build script configures CMake, builds the compiler, and executes the CTest suite.

After compilation:

```powershell
$larc = ".\build\local\compiler\larc.exe"

& $larc --version
& $larc run examples/freestanding.larp -O2
```

Expected program output:

```text
LarProg
42
```

During the initial build, Zig initializes its compilation cache in `build/zig-cache`.

### Linux

Configure and build the compiler:

```bash
cmake -S . -B build/native -G Ninja \
  "-DCMAKE_C_COMPILER=zig;cc" \
  -DCMAKE_BUILD_TYPE=Release

cmake --build build/native
```

Run the test suite:

```bash
ctest --test-dir build/native --output-on-failure
```

Execute an example:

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

The LarProg compiler is distributed under the executable name `larc`.

It supports source files with the following extensions:

- `.larp`
- `.lar`

### Available commands

| Command | Description |
|---|---|
| `larc --version` | Display compiler version information |
| `larc check <file>` | Perform analysis without generating executable code |
| `larc check <file> --lib` | Analyze a module without an entry point |
| `larc build <file>` | Compile a native executable |
| `larc run <file>` | Compile and execute a program |
| `larc fmt <file>` | Write formatted source code to standard output |
| `larc test` | Execute the test suite associated with the current build |

### Static analysis

```bash
larc check examples/main.larp
```

Check a library module:

```bash
larc check examples/modules/ratio.larp --lib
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
| `-O0` | Disable optimization; default compilation mode |
| `-O1` | Enable basic optimization |
| `-O2` | Enable a broader set of optimizations |
| `-O3` | Prioritize aggressive optimization |
| `-Os` | Optimize for executable size |

Example:

```bash
larc build examples/main.larp -O3
```

### Performance objectives

LarProg aims to achieve:

- Low runtime overhead.
- Efficient native machine-code generation.
- Minimal unnecessary memory copying.
- Predictable resource-management behavior.
- Efficient execution of numerical algorithms.
- Competitive performance in systems-oriented workloads.

Actual performance depends on the workload, optimization level, compiler implementation, target platform, and generated machine code.

### Benchmarks

The project maintains a dedicated benchmark directory for evaluating compiler and generated-code performance.

Benchmark results should be interpreted together with their methodology, compiler configuration, hardware environment, and comparison conditions.

See the [benchmark documentation](benchmarks/README.md).

No universal performance advantage over other programming languages is currently claimed.

## Freestanding Compilation

LarProg provides a restricted freestanding compilation mode that does not require the standard C runtime.

```bash
larc build examples/freestanding.larp \
  --freestanding \
  --target x86_64-linux
```

The current freestanding implementation supports:

- Static data.
- Supported computational operations.
- Program output.
- Native execution without the standard CRT.

Dynamic memory allocation, input operations, and external function calls require the regular compilation environment.

Freestanding mode currently requires a supported operating system. It does not provide complete bare-metal execution or standalone operating system kernel support.

See the [freestanding specification](docs/specification/README.md#freestanding).

## C Interoperability

LarProg supports interoperability with existing C code through its foreign function interface.

The FFI provides mechanisms for importing external functions, exporting compatible functions, and linking additional native code.

```bash
larc run examples/ffi.larp --link examples/ffi.c
```

External operations requiring explicit safety boundaries are represented through `unsafe` constructs.

This allows LarProg programs to interact with existing native libraries and system interfaces while keeping the relevant safety boundaries visible in the source code.

FFI operations remain subject to external ABI requirements and the correctness of the linked implementation.

Examples:

- [LarProg FFI example](examples/ffi.larp)
- [External C implementation](examples/ffi.c)

## Concurrency and Networking

LarProg provides foundational functionality for concurrent and network-oriented applications.

### Native threads

The threading implementation supports native execution threads and retrieval of thread results.

Threads require explicit synchronization through `join`.

See [`examples/threads.larp`](examples/threads.larp).

### Synchronization

Mutex-based synchronization allows supported shared resources to be coordinated between execution threads.

Mutex resources must be released explicitly.

See [`examples/sync.larp`](examples/sync.larp).

### Networking

The current networking implementation provides blocking TCP communication over IPv4.

It supports basic native network communication, including loopback data exchange.

Sockets require explicit closure.

See [`examples/network.larp`](examples/network.larp) and the [TCP module documentation](std/README.md#tcp).

## Self-Hosting

One of LarProg's long-term architectural objectives is to become a self-hosted programming language.

A self-hosted compiler is implemented in the language that it compiles.

The primary LarProg compiler is currently written in C17. However, an independent frontend implementation written in LarProg is already being developed in the `bootstrap/` directory.

### Bootstrap progression

| Component | Status |
|---|---|
| C17 reference compiler | Implemented |
| LarProg parser | Implemented |
| LarProg module loader | Implemented |
| LarProg semantic analyzer | Implemented, under development |
| Self-analysis of bootstrap sources | Implemented |
| MIR generation in LarProg | Planned next stage |
| LLVM IR generation in LarProg | Planned |
| Self-hosted native compiler | Long-term objective |

### Bootstrap architecture

```mermaid
flowchart TD
    A[C17 Reference Compiler] --> B[Compile LarProg Bootstrap]
    B --> C[LarProg Parser]
    C --> D[LarProg Module Loader]
    D --> E[LarProg Semantic Analyzer]
    E --> F[Self-Analysis]
    E -.-> G[Future MIR Generation]
    G -.-> H[Future LLVM IR Generation]
    H -.-> I[Future Self-Hosted Compiler]
    I -.-> J[Compile Compiler Source]
    J -.-> I
```

Solid connections represent the current bootstrap direction. Dashed connections represent future development stages.

### Running the bootstrap frontend

Parse a source file and display its AST:

```powershell
& $larc run bootstrap/parse.larp -O2 -- examples/main.larp --ast
```

Load a multi-module program:

```powershell
& $larc run bootstrap/load.larp -O2 -- examples/modules/main.larp
```

Perform semantic analysis and display symbols:

```powershell
& $larc run bootstrap/check.larp -O2 -- examples/main.larp --symbols
```

Analyze the bootstrap compiler's own source code:

```powershell
& $larc run bootstrap/check.larp -O2 -- bootstrap/check.larp
```

The final command analyzes the semantic analyzer's own module graph and reports its declaration count.

The [bootstrap analysis integration test](tests/integration/analysis.py) compares diagnostics produced by the LarProg implementation with those produced by the C reference compiler.

The next major milestone is lowering the analyzed syntax tree into MIR using LarProg itself.

The project is not yet fully self-hosted. Native executable generation continues to depend on the C17 compiler.

For implementation details, see the [bootstrap documentation](bootstrap/README.md).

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
| Pattern matching | [Match expressions](examples/match.larp) |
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

Windows:

```powershell
"2" | & $larc run examples/modules/main.larp
```

Linux:

```bash
echo 2 | "$larc" run examples/modules/main.larp
```

Expected output:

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

Execute the test suite through CTest:

```bash
ctest --test-dir build/native --output-on-failure
```

Alternatively, use the compiler's test command:

```bash
larc test
```

### Ownership regression tests

Dedicated memory tests verify that known invalid ownership operations are rejected.

These tests help prevent regressions in resource-state tracking and control-flow-sensitive analysis.

### Bootstrap consistency

The bootstrap frontend is tested against the reference compiler to identify differences in supported semantic behavior and diagnostics.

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
├── bootstrap/         # Frontend implemented in LarProg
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

The current implementation has the following documented limitations:

| Component | Current limitation |
|---|---|
| Module graph | Maximum of 128 source files |
| Source data | Maximum of 1 MiB per program graph |
| Token stream | Maximum of 32,768 tokens |
| Diagnostics | Source offsets are measured in bytes |
| Target architectures | x86-64 only |
| Target operating systems | Windows and Linux |
| Networking | Blocking TCP/IPv4 |
| Thread management | Explicit `join` required |
| Resource management | Explicit closure of sockets and mutexes |
| Freestanding mode | Restricted functionality; requires an operating system |
| Self-hosting | Native code generation still depends on the C17 compiler |
| API stability | No stable compatibility guarantees |

The language specification and implementation may evolve substantially before the first stable release.

## Development Roadmap

LarProg is being developed incrementally, with emphasis on compiler correctness, language consistency, performance, and architectural independence.

### Current development stage — 0.5.0

The current foundation includes:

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
- [x] TCP networking.
- [x] Restricted freestanding compilation.
- [x] Bootstrap parser written in LarProg.
- [x] Bootstrap module loader.
- [x] Bootstrap semantic analyzer.
- [x] Analysis of the bootstrap frontend's own source code.

### Proposed next development stages

- [ ] Expand ownership and lifetime analysis.
- [ ] Implement MIR generation in LarProg.
- [ ] Implement backend code generation in LarProg.
- [ ] Expand standard library coverage.
- [ ] Improve compiler diagnostics.
- [ ] Extend compiler optimization capabilities.
- [ ] Improve compiler scalability.
- [ ] Expand automated and regression testing.
- [ ] Establish reproducible performance benchmarks.
- [ ] Develop additional developer tooling.
- [ ] Evaluate additional target architectures.
- [ ] Complete the self-hosting transition.
- [ ] Stabilize the language specification.
- [ ] Establish compatibility guarantees.
- [ ] Prepare the first stable release.

These objectives represent the intended direction of development rather than guaranteed release commitments.

The authoritative development plan is maintained in [`ROADMAP.md`](ROADMAP.md).

## Documentation

| Resource | Description |
|---|---|
| [Language Specification](docs/specification/README.md) | Syntax, semantics, and language behavior |
| [Formal Grammar](docs/grammar/0.5.ebnf) | EBNF grammar for LarProg 0.5 |
| [Compiler Architecture](docs/architecture/README.md) | Internal compiler design |
| [Standard Library](std/README.md) | Standard library modules and APIs |
| [Bootstrap Documentation](bootstrap/README.md) | Self-hosting infrastructure |
| [Examples](examples/) | Practical language examples |
| [Test Suite](tests/) | Compiler and language validation |
| [Benchmarks](benchmarks/README.md) | Performance evaluation |
| [Roadmap](ROADMAP.md) | Planned development |
| [Changelog](CHANGELOG.md) | Version history |
| [Continuous Integration](https://github.com/Myrmix456/LarProg/actions/workflows/test.yml) | Automated build and test results |

## Contributing

LarProg is an open-source project. Technical feedback, reproducible bug reports, implementation improvements, and documentation contributions are welcome.

Potential contribution areas include:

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

Built with C17. Powered by LLVM. Moving toward self-hosting.
