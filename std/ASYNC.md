# Thread-backed futures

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
your own thread or polling during a join returns `Err`. The registry can hold
256 unjoined workers per process. The API has no task cancellation, coroutine
scheduler or automatic propagation of a worker's runtime errors.
