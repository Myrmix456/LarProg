# Asynchronous I/O

Import `std.aio` for operations that can overlap with other work. Each submission
returns `Result[aio::Operation, text]`. A successful submission reserves a slot.
I/O errors are reported when the operation is collected.

The [two-file example](../examples/aio.larp) reads two paths from standard input
and prints their combined byte count. Run it from the repository root.

```sh
printf 'README.md\nLICENSE\n' | larc run examples/aio.larp -O3
```

## Submitting operations

| Operation | `Completion.data` | `Completion.code` |
|---|---|---|
| `read_file(path)` | Entire UTF-8 file | Byte count |
| `write_file(path, data)` | Empty | Bytes written after creating or truncating the file |
| `append_file(path, data)` | Empty | Bytes appended |
| `get(url)`, `post_json(url, json)`, `post`, `put`, `patch`, `delete`, `request` | UTF-8 response body | HTTP status, including 4xx and 5xx |
| `receive(sock)` | Empty | TCP byte from 0 to 255, or -1 at EOF |

HTTP helpers take the [same arguments as std.http](NETWORK.md#sending-request-bodies). The pool copies the URL, method, media type and data before returning a handle.

File reads and HTTP bodies are limited to 4 MiB each. Embedded NULs and invalid
UTF-8 return errors. Paths use UTF-8, including on Windows. The HTTP operation
uses the same certificate checks, backend and redirect policy as
[`std.http`](NETWORK.md). Files use binary mode and preserve line endings.
A write can partially change its destination on error. Await the preceding
write before submitting a dependent read or append to the same file.

## Waiting and cancellation

All functions take a live `Operation`. Copies share one underlying slot.

| Call | Result | Effect |
|---|---|---|
| `poll(op)` | `Result[bool, text]` | Check readiness with zero timeout. |
| `wait(op, ms)` | `Result[bool, text]` | Return true if complete and false on timeout. Use -1 to wait indefinitely, or 0 through 2,147,483,647 milliseconds. |
| `await(op)` | `Result[Completion, text]` | Wait for completion, copy the result into the caller's region and consume the handle, including on I/O failure. |
| `cancel(op)` | `Result[bool, text]` | Invalidate the handle. Remove queued work or discard the result of work already running. |

Both successful and failed operations become ready. Repeated polls preserve
the result. A timeout leaves the handle usable. Call `await` or `cancel` once
on each successful submission, including on early returns. A stale copy
cannot retrieve or cancel a subsequent operation in the same slot.

```larp
use std.aio;

task fetch(url: text) -> Result[text, text] {
    bind request = aio::get(url)?;
    when !aio::wait(request, 1500)? {
        bind cancelled = aio::cancel(request)?;
        give Err("request timed out");
    }
    bind response = aio::await(request)?;
    when response.code != 200 { give Err("unexpected HTTP status"); }
    give Ok(response.data);
}
```

## Runtime limits

* Operation records are allocated on submission. A FIFO queue feeds the
  workers. Collect results promptly to release retained response buffers.
* `aio::workers() -> i64` reports the number of file and HTTP(S) workers
  started by this process, including idle workers. The pool starts empty.
  When capacity is available the first submission starts one worker.
  Each subsequent submission may
  start one more when queued and active operations occupy all existing
  workers, up to four. Sequential submissions with an await between them
  reuse one worker. A TCP receive does not start a worker.
* Set `LARPROG_IO_WORKERS` before the first file or HTTP submission to cap
  concurrent file and HTTP operations. Use a single digit from 1 through 4.
  Missing and invalid values default to 4. The shared `LARPROG_MAX_THREADS`
  limit may leave fewer slots for I/O. Caller-assisted operations count
  against the I/O limit and do not start an additional thread.
* When the shared limit leaves no I/O worker, submissions can queue. In
  this case `await(op)` or `wait(op, -1)` can execute that operation on
  the caller's thread, even ahead of other queued operations. A blocking
  native call occupies the caller until it returns, including after a
  cancellation request. Polling and timed waits do not run blocking calls.
  A polling loop alone cannot advance such a queue. Use an unbounded wait,
  cancel the operation or provide capacity for background workers. With
  one worker slot in total, avoid protocols that require concurrent
  blocking requests to complete one another.
* New jobs wake one idle worker. Completion and cancellation use a separate
  notification for callers waiting for results. The runtime copies
  inputs at submission. Active native calls can finish after cancellation,
  retaining their slot until completion. Cancellation cannot undo writes.
  Normal process exit drains outstanding file and HTTP work, even if a
  tight thread budget prevented the pool from starting.
* TCP receives reserve a single reader on a connected `net::Socket`.
  Polling or waiting drives the read with epoll on Linux and an overlapped
  peek via IOCP on Windows. A pending socket consumes no pool worker. A send may proceed
  concurrently. A second reader and socket close are rejected until the
  lease ends. Cancellation during a concurrent wait may race a delivered
  byte. Allow the waiter to return before reusing that socket.
* For CPU work in a separate thread, see [thread futures](ASYNC.md).
  The [integration test](../tests/integration/aio.py) uses a loopback server
  that waits for two and then four concurrent requests before responding.
  It also checks queued cancellation and draining outstanding writes at exit.
