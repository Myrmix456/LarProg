# Building applications with LarProg

This guide covers the self-hosted compiler and its hosted standard library on x86-64 Windows, x86-64 Linux and ARM64 Linux. Start with the [build instructions](../README.md#getting-started) and put the directory containing `larc` on your `PATH`. The commands below use the default `--compiler=larprog`. The C bootstrap compiler implements an earlier language subset.

| Goal | Start here |
|---|---|
| Build an application from local or versioned libraries | [Packages and lockfiles](#packages-and-lockfiles) |
| Try an expression | [Interactive sessions](#interactive-sessions) |
| Work with numeric data | [Scalar types and record receivers](#scalar-types-and-record-receivers) |
| Require record fields or methods in a generic task | [Structural traits](#structural-traits) |
| Return a callable with a captured value | [Closures](#closures) |
| Overlap disk reads, HTTP requests and TCP receives | [Asynchronous I/O](#asynchronous-io) |
| Run work on a separate thread | [Pooled and dedicated futures](#pooled-and-dedicated-futures) |
| Call a native library | [C interoperability](#c-interoperability) |
| Store and traverse data | [Vectors, maps and sets](#vectors-maps-and-sets) |
| Process a document | [Text, JSON, CSV and regular expressions](#text-json-csv-and-regular-expressions) |
| Read a remote resource | [HTTP, TLS and sockets](#http-tls-and-sockets) |
| Use local platform services | [Files, SQLite and graphics](#files-sqlite-and-graphics) |

## Packages and lockfiles

The [readings project](samples/readings) combines an HTTP client, JSON parsing, string formatting and a local [statistics module](samples/readings/stats.larp). The module collects the first three integer readings in a `Vec[f64]` and computes their mean. The [integration test](../tests/integration/web_client.py) supplies a loopback server and checks both a successful response and HTTP 404.

```sh
cd docs/samples/readings
larc lock
larc run --locked
```

Enter an HTTP or HTTPS URL on standard input. A response containing `{"site":"Luna π","readings":[2,-1,8]}` prints `Mean at Luna π` followed by `3` on the next line.

### Create a project

Create two sibling directories from a workspace where neither name exists yet.

```sh
larc new common --lib
larc new demo
cd demo
larc add helper ../common
```

The generated library exports `answer()` from `common/src/lib.larp`. The application imports it by the alias supplied to `larc add`. Replace `demo/src/main.larp` with the following code.

```larp
use helper;

task main() -> i64 {
    show helper::answer();
    give 0;
}
```

Run these commands from `demo`. The last command prints `42`.

```sh
larc check --locked
larc build --locked -O2
larc run --locked
```

`larc build` writes the executable in the project directory using the package name. Run `larc check` inside a library project to check it without a `main` task. To pass arguments to an application, place them after `--` as in `larc run . --locked -- input.csv`. An explicit source path such as `larc run src/main.larp` selects single-file mode and bypasses package resolution.

### Manifest format

The application now has this `Lar.toml`. The parser accepts a small subset of TOML with quoted string values and full-line `#` comments.

```toml
[package]
name = "demo"
version = "0.1.0"
kind = "bin"

[dependencies]
helper = "../common"
```

- `kind` is `"bin"` or `"lib"`. The version has three numeric components. Package names may contain hyphens after the first character. Use ASCII identifiers for aliases and leave `std` reserved.
- Local dependencies resolve offline from paths relative to the declaring manifest. Use forward slashes even on Windows. The path can point to a library directory or one `.larp` source file, for example `larc add rates ./vendor/rates.larp`.
- Each library contributes its `src/lib.larp` entry module. List other modules as dependencies. The resolver stages the entry and dependency sources by alias in a temporary directory. It does not copy an entire source tree.
- All aliases share one namespace, including transitive dependencies. Reusing an alias for the same normalized path shares the module. Cycles, conflicting aliases and binary packages used as libraries are errors. The current limits are 127 dependencies and 16 KiB per manifest.

### Reproducible local builds

Commit `Lar.toml` and `Lar.lock` together and keep the referenced sources available at the same relative paths. The lockfile records aliases in sorted order, normalized paths, library names and versions, and a fingerprint of each dependency's source. The fingerprint detects local edits. It provides no authenticity guarantee. For registry releases, the lock records SHA-256 digests of the manifest and source. See [versioned packages](registry.md) to create a registry, choose compatible releases or build from a cached lock.

| Command | Behavior |
|---|---|
| `larc add ALIAS PATH` | Validates the dependency graph and updates the manifest and lockfile. |
| `larc add name@^1.2.0` | Add a compatible stable release from the root package's registry. |
| `larc update` | Refresh version selections against the latest registry indexes. |
| `larc lock` | Regenerates the lockfile after intentional dependency edits. |
| `larc check`, `larc build`, `larc run` | Resolves paths and versioned dependencies and refreshes a missing or stale lockfile. |
| Add `--locked` to any of those three commands | Fails if the existing lockfile differs or is missing. Use this in CI. |

See the [resolver](../bootstrap/packages.larp) and [package integration tests](../tests/integration/packages.py) for conflict handling, lock invalidation and argument forwarding.

## Workspaces

Group existing packages by placing a UTF-8 `Lar.workspace` at their common
root. Each line declares a package directory or marks a binary package as a
test. The test binary uses the same manifest, dependency and exit-code rules
as an ordinary application. Give the test package its own `src/main.larp`
and use `larc add` inside it to reference libraries under test.

```text
# Relative directories, including spaces, are written without quotes.
package libraries/core
package desktop client
test tests/integration
```

Run these commands from the directory containing `Lar.workspace`.

| Command | Behavior |
|---|---|
| `larc workspace check` | Check all packages, including test binaries, in declaration order. |
| `larc workspace build -O2` | Check all packages, then build each ordinary binary in its directory. Libraries are compiled into binaries that use them. |
| `larc workspace test -O2` | Check all packages, then run each test binary in its own directory. A missing test entry or the first nonzero exit fails the command. |

Every action uses `--offline --locked` automatically. Both flags can also be
specified explicitly. Each member keeps its own `Lar.lock`, registry cache
and dependency graph. Run `larc lock` separately inside affected packages
after an intentional dependency change. Workspace builds stop on a stale
lock before building any binaries. Failures during linking or test execution
do not roll back earlier successful actions. Only run tests from trusted
projects. Offline resolution does not restrict network access for test code.

Use unique package names, up to 127 members and a workspace file up to
64 KiB. Separate directory components with `/`. Empty components, symbolic
links, junctions, `.`, `..`, and components ending with a dot or space are
rejected. Workspace commands currently execute sequentially.

## Interactive sessions

Start `larc repl`, then enter one complete line at a time.

```text
bind x = 7;
x * 6
42
:reset
f32(7) / f32(2)
3.5
:quit
```

An expression without a trailing semicolon is printed. A statement ending with `;` runs once. Successful `use`, `task`, `bind` and `vary` declarations carry over as source code. Each line compiles and runs a fresh program, so initializers run again and later assignments do not persist. Failed lines leave the saved declarations intact. Use `:reset` to clear them. An empty line or `:quit` ends the session.

## Scalar types and record receivers

```larp
record Pixel { r: byte; weight: f64; col: u32; }

task scaled(p: Pixel, by: f64) -> f64 {
    give p.weight * by;
}

task main() -> i64 {
    bind p = Pixel(u8(9), 2.25, u32(7));
    show p.scaled(2.0);
    show f32(7) / f32(2);
    show u8(255) + byte(2);
    show 'Ж';
    give 0;
}
```

This prints `4.5`, `3.5`, `1` and `Ж` on separate lines. The compiler resolves `p.scaled(2.0)` to the in-scope task `scaled(p, 2.0)`. Declare the receiver as the first parameter. Ordinary argument checks apply and a record passed by value is copied.

| Type | Representation | Example |
|---|---|---|
| `i64` | Signed 64-bit integer, the default for integer literals | `i64(-3.75)` gives `-3` |
| `f32`, `f64` | Single and double precision. Decimal literals default to `f64` | `f32(0.125)`, `2.0` |
| `u8`, `byte` | Two spellings of the same unsigned 8-bit type | `byte(255)` |
| `u32` | Unsigned 32-bit integer | `u32(-1) / u32(2)` gives `2147483647` |
| `usize` | Unsigned 64-bit integer on supported targets | `usize(1024)` |
| `char` | A 32-bit character value, displayed as UTF-8 | `'Ж'`, `char(128161)` |

Write digits on both sides of the decimal point. Use explicit conversions for mixed arithmetic. For example, `2 + 0.5` is rejected and `f64(2) + 0.5` is valid. Floating-point remainder and character arithmetic are rejected. Integer narrowing discards high bits. Unsigned arithmetic wraps at its type width. Floating-point conversions to integers truncate toward zero and saturate outside the destination range. Use these numeric and character literals in task bodies. The compile-time constant evaluator currently accepts `i64`, `bool` and `text`.

## Structural traits

A `trait` lists the fields and receiver tasks a record must provide. Put the trait name after a generic task parameter to have the compiler check the requirements at specialization time.

```larp
trait Scalable {
    x: i64;
    task scaled(i64) -> i64;
}

record Point { x: i64; y: i64; }

task scaled(p: Point, factor: i64) -> i64 {
    give (p.x + p.y) * factor;
}

task measure[T: Scalable](p: T) -> i64 {
    give p.scaled(3) + p.x;
}

task main() -> i64 {
    show measure[Point](Point(2, 4));
    give 0;
}
```

This prints `20`. `Point` qualifies because it has an `i64` field named `x` and the module containing `measure` defines a matching `scaled` task. The trait signature omits the receiver. The implementation takes the concrete record as its first parameter, followed by the declared argument types.

The compiler checks every requirement, including those unused in the task body. Missing members, different field types and mismatched method signatures produce `E426`. A bound that does not name a trait produces `E425`. Combine bounds with `+`. Associated types are declared in the trait and inferred from matching members or supplied by position at the bound, as in `[T: Source[i64] + Named]`. A record can supply a typed closure field as a method. See [the complete examples](toolchain.md#structural-interfaces-and-associated-types). To share a contract, declare `pub trait Scalable` in a module called `shapes`, import it with `use shapes;` and write `[T: shapes::Scalable]`. The [interface tests](../tests/integration/interfaces.py) exercise this arrangement.

## Closures

An anonymous `task` is a value. Its type is `Closure[ReturnType, Arg1, ...]`, with zero to 31 arguments. `Closure[i64]` takes no arguments. Plain `Closure` abbreviates `Closure[i64, i64]`.

```larp
record Counter { bump: Closure; read_now: Closure[i64]; }

task counter(start: i64) -> Counter {
    vary state = start;
    bind bump = task(delta: i64) -> i64 {
        state <- state + delta;
        give state;
    };
    bind read_now = task() -> i64 { give state; };
    give Counter(bump, read_now);
}
task main() -> i64 {
    bind a = counter(10);
    bind b = counter(0);
    show a.bump(4);
    show a.read_now();
    show b.read_now();
    give 0;
}
```

This prints `14`, `14`, `0`. Both callbacks from the first call see the same mutable cell, including after `counter` returns. Each invocation and each loop-local declaration creates independent state. A `bind` or parameter is captured by value. Copies of the resulting closure share its environment. Captures can include text, records, fixed arrays and other closures. Heap owners, borrowed views, growable handles and raw pointers cannot escape into a closure (`E430`).

When a `vary` array is shared with a closure, finish using any slice of that array before invoking a callback. Put the slice in a separate block. The compiler conservatively rejects calls that could reach borrowed shared data, including calls through fields and higher-order tasks (`E431`).

For partial application, `closure(add, 2)` binds the first argument of a named task by value. Supply more leading arguments to bind more parameters, or use `closure(add)` to turn the entire task into a callable. Arguments and results are checked statically. The compact single-`i64` form remains available to the C seed. Use the self-hosted compiler for anonymous tasks and general signatures.

Environments and shared cells use the current thread's region. They survive their defining stack frame and are reclaimed with the region. Avoid accumulating long-lived captures in a tight loop. Tasks that need an allocated environment require a hosted target. See the [executable examples](../tests/integration/closures.py) for generic factories, chained calls and callbacks stored in vectors.

## Pooled and dedicated futures

[`std.async`](../std/async.larp) supports both a pool and dedicated threads. Pass a named task with signature `(i64) -> i64` to `thread::spawn`, perform independent work on the caller, then collect the result.

```larp
use std.async;
use std.thread;

task square(n: i64) -> i64 { give n * n; }

task sum_squares() -> Result[i64, text] {
    bind job = async::future(thread::spawn(square, 3)?);
    bind local = square(4);
    bind remote = async::await(job)?;
    give Ok(local + remote);
}

task main() -> i64 {
    match sum_squares() {
        Ok(total) { show total; give 0; }
        Err(msg) { show msg; give 1; }
    }
}
```

This prints `25`. Use `async::poll(job)` when you have other work to do between checks. It returns `Ok(false)` while pending or `Ok(true)` when ready, preserving the result. If you only need to wait, `async::await(job)` blocks until the worker exits and releases the slot.

Await each successful spawn exactly once, including on error paths. Calling `thread::join` on the original thread also consumes its result. Copies share the same handle, so polling or awaiting a consumed future returns `Err`. Up to 256 dedicated threads can remain unjoined per process. For short jobs use `async::spawn(square, 3)?` instead of wrapping a new thread. The scheduler shares four workers and runs each job to completion. The [channel example](../examples/scheduled.larp) demonstrates communication between workers. See the [future guide](../std/ASYNC.md) and [lifetime tests](../tests/integration/futures.py).

## Asynchronous I/O

[`std.aio`](../std/AIO.md) submits UTF-8 file reads, writes, appends, HTTP(S) requests and TCP byte receives. Use `aio::poll(op)` to check readiness or `aio::wait(op, milliseconds)` to limit the wait. A timeout preserves the operation. Collect each result once via `aio::await(op)` or discard it via `aio::cancel(op)`.

The [two-file example](../examples/aio.larp) reads two paths from standard input. It starts both operations before waiting and collects the second result even if the first read fails. To run it from PowerShell in the repository root, use the following command.

```powershell
"README.md", "LICENSE" | larc run examples/aio.larp -O3
```

## C interoperability

Save this Windows or Linux example as `pixels.larp`. It passes a record by address, receives a double and exports a callback that C calls with a single-precision argument.

```larp
record Pixel { r: byte; weight: f64; col: u32; }
extern "C" task adjust(p: *Pixel, delta: f32, factor: f64) -> f64;
extern "C" task bump(ptr: *void) -> void;
export "C" task half(f: f32) -> f32 { give f / f32(2); }

task main() -> i64 {
    vary p = Pixel(u8(9), 2.25, u32(7));
    vary x = f32(2.0);
    unsafe {
        show adjust(&p, x, 3.0);
        bump(&x);
        bind ref = &x;
        *ref <- *ref + f32(1.0);
    }
    show x;
    show p.col;
    give 0;
}
```

Save the native definitions alongside it as `bridge.c`.

```c
#include <stdint.h>

typedef struct { uint8_t r; double weight; uint32_t col; } Pixel;
extern float half(float);

double adjust(Pixel *p, float delta, double factor) {
    p->weight += half(delta);
    p->col += p->r;
    return p->weight * factor;
}

void bump(void *p) { *(float *)p += 2.5f; }
```

Run `larc run pixels.larp --link bridge.c -O2`. The output is `9.75`, `5.5` and `16`. For an executable and inspectable LLVM IR, use `larc build pixels.larp --link bridge.c --emit-ir`. The [ABI test](../tests/integration/numeric_abi.py) exercises the same field layout at `-O0` and `-O3`.

| LarProg declaration | C declaration |
|---|---|
| `i64`, `c_int` | `int64_t`, `int` respectively. `c_int` converts through 32 bits at the boundary. |
| `f32`, `f64` | `float`, `double` |
| `byte` or `u8`, `u32`, `usize` | `uint8_t`, `uint32_t`, `size_t` |
| `char` | `uint32_t` |
| `text` parameter | Borrowed `const char *` with NUL-terminated UTF-8 |
| `*T`, `*void` | Typed pointer, opaque `void *` |
| `void` imported result | `void` |

The compiler relies on your declarations. Match native field order, widths and alignment, including padding. A `*void` parameter accepts typed pointers. Dereferencing it requires a typed pointer.

Non-generic records containing only numeric scalars, including `byte` and `char`, can also cross the C boundary by value in either direction. A C function taking and returning `struct Pair { float x, y; }` can be declared as follows.

```larp
record Pair { x: f32; y: f32; }
extern "C" task rotate(p: Pair) -> Pair;
```

The driver selects Windows x64, System V x86-64 or Linux AArch64 argument and return conventions from the build target. The [ABI tests](../tests/integration/record_abi.py) exercise two-way calls, homogeneous floats, mixed records, alignment padding and register exhaustion. Use pointers for nested records. Variadic signatures, packed structures and bit fields are outside this interface.

Keep external calls, address-taking and dereferences inside `unsafe`. Pass addresses of live mutable values. The native caller must supply valid aligned memory and respect the lifetime of borrowed addresses and strings. In particular, never retain a pointer to a LarProg local after the call. Use hosted builds for native imports and for `show` on floating-point numbers, unsigned integers and characters.

## Vectors, maps and sets

The caller owns a buffer. Cell zero stores metadata, so a one-cell buffer starts with room for zero elements. The [fixed-capacity example](../examples/containers.larp) uses `edit(buffer)` to keep that limit explicit. With `std.dynamic`, a call may replace the backing allocation while the owner stays in scope.

```larp
use std.dynamic;
use std.vec;
use std.maps;

task names() -> Result[i64, text] {
    vary items = heap[vec::Vec[text]](1, vec::empty[text](""));
    vary prices = heap[maps::HashMap[i64]](1, maps::empty[i64](0));
    vary tags = heap[maps::HashSet](1, maps::empty_set());
    bind first = dynamic::push[text](grow(items), "pear")?;
    bind size = dynamic::put[i64](grow(prices), "pear", 3)?;
    bind added = dynamic::add(grow(tags), "fruit")?;
    give maps::get[i64](prices[:], "pear");
}
```

The task returns `Ok(3)`. The first expansion provides at least eight slots. Vectors double when full. Maps and sets rehash before a new key would take the load above 75%. Updating an existing key preserves capacity. Restart iteration after mutation.

Only a mutable heap owner can be passed as `grow(owner)`. The compiler rejects outstanding views and other uses of the same buffer in the expression. A task taking `Grow[T]` can exchange two such buffers with `swap_storage`. Ordinary scope cleanup frees the old allocation. The fixed-capacity functions return `Err` on overflow and work with the C seed.

| Collection | Operations |
|---|---|
| [`vec::Vec[T]`](../std/vec.larp) | Zero-based `get`, `set`, `remove`, `push`, `pop`, `copy`, `clear`, `count`, `capacity` |
| [`maps::HashMap[T]`](../std/maps.larp) | `text` keys and values of type `T`. Use `put`, `get`, `remove` and `count`. |
| [`maps::HashSet`](../std/maps.larp) | `text` keys. Use `add`, `contains`, `discard` and `set_count`. |

For traversal, start the cursor at zero and call `vec::next[T]`, `maps::next[T]` or `maps::set_next`. A successful step contains `value` and the next cursor in `next`. A map step yields a key. Call `get` to read its value. End of iteration returns `Err`. Avoid structural changes during traversal. Hash tables use linear probing, so reserve spare capacity to keep probe chains short.

[`std.hash`](../std/hash.larp) provides a stable string hash. [`std.random`](../std/random.larp) provides deterministic draws for simulations. `random::below(random::seed(1), 6)` returns a draw with `value` in the range 0 through 5 and `next` for the next call. The allowed upper bound is 1 through 2,147,483,646. These functions are unsuitable for generating secrets.

## Text, JSON, CSV and regular expressions

### Unicode text

`len("π")` gives one Unicode scalar and `bytes("π")` gives two UTF-8 bytes. [`std.strings`](../std/strings.larp) wraps `text` in an immutable `String` record. `strings::from(s)` records `value`, `length` and `octets`. `append` returns a new record. `next` walks scalar values and `rune` encodes one valid nonzero Unicode scalar as text.

| Operation | Contract |
|---|---|
| `find(s, needle)` | Scalar offset, or `-1` if absent. An empty needle matches at zero. |
| `replace(s, old, replacement)` | Replaces non-overlapping matches. An empty pattern inserts at every boundary. |
| `split(s, separator, edit(out))` | Preserves empty fields and returns their total count. An empty separator or insufficient space fails without changing the destination. |
| `join(parts, separator)` | Concatenates the supplied slice. Pass only the populated prefix after splitting. |
| `format(pattern, args)` | Substitutes `text` arguments for `{}`. Escape braces as `{{` and `}}`. Use `integer(x)` to format an `i64` argument. |

### JSON

[`std.json`](../std/json.larp) validates the whole document and returns JSON fragments as text. This preserves the source digits of numbers. For example, this task reads the first string in an array.

```larp
use std.json;

task first_label(source: text) -> Result[text, text] {
    bind items = json::get(source, "items")?;
    bind item = json::at(items, 0)?;
    give json::unquote(item);
}
```

With `{"items":["Moon","Sun"]}` the task returns `Ok("Moon")`. Use `parse` to validate and trim a document, `quote` to encode a string and `integer` to check an integer against the `i64` range. `get` chooses the first matching key. Queries reparse their input. The nesting limit is 64 containers. Escaped UTF-16 surrogate pairs decode to a single scalar. Unpaired surrogates fail validation, and `unquote` rejects embedded NUL. See the [JSON example](../examples/json.larp).

### CSV

[`std.csv`](../std/csv.larp) reads a field with `csv::next(source, cursor)`. Start at zero, process `value`, inspect `row_end` and advance to `next`. Process the final value before stopping on `done`. The reader accepts LF, CRLF and CR. `csv::row(fields)` quotes every field, doubles internal quotes and appends CRLF. See the [text and CSV example](../examples/strings_csv.larp).

### Regular expressions

[`std.regex`](../std/regex.larp) takes the pattern first. `find` returns the earliest scalar offset or `-1`. `search` tests for a match anywhere. `full_match` requires the whole string. Each returns a `Result` so a malformed pattern can be distinguished from an ordinary mismatch.

The matcher supports concatenation, `.` except LF, `^` and `$` anchors, character classes, ranges, negation, and `?`, `*` and `+` repetition. The shorthands `\d`, `\w` and `\s` use ASCII rules. Double the backslash inside LarProg strings, as in `regex::full_match("^[a-z_]+\\d*$", "user_id42")`. Grouping, alternation, counted repetition and backreferences are rejected. The implementation tracks active prefixes without recursive backtracking. See the [example](../examples/regex.larp) and [differential tests](../tests/integration/regex.py).

## HTTP, TLS and sockets

[`std.http`](../std/http.larp) supports GET, POST, PUT, PATCH and DELETE over HTTP or HTTPS. Use [`post_json(url, json)`](../examples/http_post.larp) for JSON or `request(method, url, body, content_type)` for a custom UTF-8 payload. Pair the response status check with a JSON query so a server error is handled before trying to decode its body.

```larp
use std.http;
use std.json;

task fetch_name(url: text) -> Result[text, text] {
    bind response = http::get(url)?;
    when response.status != 200 { give Err("expected HTTP 200"); }
    bind field = json::get(response.body, "name")?;
    give json::unquote(field);
}
```

`http::get` returns HTTP error statuses as ordinary responses. Transport failures, rejected certificates, invalid UTF-8, embedded NUL and bodies over 4 MiB return `Err`. The client uses direct connections and leaves redirect handling to the application. Windows uses WinHTTP. Linux requires `libcurl.so.4` with TLS support and system CA certificates. See the [network guide](../std/NETWORK.md) for URL rules, timeouts and certificate checks, and the [command-line client](../examples/http_get.larp) for a complete application.

[`std.net`](../std/net.larp) provides DNS resolution, TCP and UDP over IPv4 and IPv6. `net::resolve(host, 0)` selects the first available family. Supply `4` or `6` to constrain the lookup. Socket operations can block indefinitely. Close each socket on every exit path. See the [TCP](../examples/network.larp) and [UDP](../examples/udp.larp) examples.

## Files, SQLite and graphics

### Streaming files

[`std.stream`](../std/stream.larp) opens binary streams in `"r"`, `"w"` or `"a"` mode. Write mode truncates existing data. `read_byte` returns a value from 0 to 255 or `-1` at EOF. `read_line` returns a record with `value` and `eof`. An empty line has `eof == false`. The reader strips LF and its preceding CR, accepts a final unterminated line, and rejects malformed UTF-8, embedded NUL and lines over 1 MiB. Use `write` for text and `write_byte` for binary output.

Keep the result of the operation in a local variable, close the file, then propagate the result. Calling `?` on a failed operation before closing the file would leave the handle open. Check `close` itself for buffered write failures. The [streaming example](../examples/stream.larp) reads a path from standard input.

### SQLite

[`std.sqlite`](../std/sqlite.larp) uses `winsqlite3.dll` on Windows and `libsqlite3.so.0` on Linux. Open `":memory:"` for a temporary database. Bind parameters starting at 1 and read columns starting at 0. Each connection supports one active statement. Always `finish` the statement before calling `close` on the connection, including on error paths. See the [API guide](../std/SQLITE.md) and [prepared-statement example](../examples/sqlite.larp).

### Native canvas

[`std.gui`](../std/gui.larp) exposes a single main-thread software canvas backed by Win32 on Windows and SDL2 (`libSDL2-2.0.so.0`) on Linux. `gui::open(title, width, height)` accepts dimensions from 1 through 4096 and keeps the window hidden until `present()`. Draw a rectangle with `rect(x, y, width, height, rgb)`, using a packed 24-bit RGB integer. `pixel(x, y)` reads the backing buffer. Process events with `poll(ms)`, where the delay is 0 through 1000 milliseconds, and release the window with `close()`. The [canvas example](../examples/gui.larp) shows a complete event loop.
