# Futures and channels

Use `async::spawn(worker, n)?` to queue a small computation on a pool of four
workers. Pass a named task with signature `(i64) -> i64`. A submission made
inside a pool job executes inline so joining a child does not require another
free worker. Each job has a separate mutex owner identity. Always collect the
result once. Waiting for unrelated jobs inside the same pool can deadlock
when all workers block.

[This example](../examples/scheduled.larp) sends a value across a bounded
`std.channel` queue. Multiple producers and consumers may share the channel
ID. `send` waits for space, `receive` waits for data. `try_send` and
`try_receive` return an error if they would block. `close` wakes waiters and
prevents more sends. Drain the queue and call `release` after all users finish.
A channel holds between 1 and 16,777,216 i64 values.

## Dedicated threads

Use `std.async` when a worker can run independently while the caller continues
doing useful work. Each worker uses a native thread and takes and returns one
`i64`. A future shares its underlying thread handle and holds no extra resources.

```larp
use std.async;
use std.thread;

task twice(n: i64) -> i64 { give n * 2; }

task compute() -> Result[i64, text] {
    bind job = async::future(thread::spawn(twice, 20)?);
    bind local = twice(1);
    bind remote = async::await(job)?;
    give Ok(local + remote);
}

task main() -> i64 {
    match compute() {
        Ok(total) { show total; give 0; }
        Err(reason) { show reason; give 1; }
    }
}
```

The program prints `42`. The compiler checks the worker signature at the
`thread::spawn` call. A worker starts as soon as the OS schedules it.

| Operation | Return type | Behavior |
| --- | --- | --- |
| `async::future(worker)` | `async::Future` | Wrap an existing `thread::Thread`. |
| `async::poll(job)` | `Result[bool, text]` | Check whether the worker finished computing. Repeated polls leave its result available. |
| `async::await(job)` | `Result[i64, text]` | Block until the worker exits, return its result and release the thread slot. |

Use `poll` once per event-loop iteration when other work is available. If all
that remains is waiting for the result, call `await` directly to avoid spinning.
The lower-level equivalent of `async::poll` is `thread::ready`.

Await each successful spawn exactly once, including on error paths, before
leaving `main`. Joining the original thread also consumes the result. A copied
future becomes stale when any copy is awaited. Polling a stale handle, polling
your own thread or polling during a join returns `Err`. The limit of 256
unjoined dedicated threads does not apply to queued jobs submitted with
`async::spawn`. The API has no task cancellation, coroutine
scheduler or automatic propagation of a worker's runtime errors.
