# Futures and channels

Use `async::spawn(worker, n)?` to queue a small computation. Pass a named
task with signature `(i64) -> i64`. A nested `spawn`
or `spawn_in` executes inline. Use `fork_in` to queue a child for parallel
execution. Each job has a separate mutex owner identity. Always collect
the result once.

Tasks and groups have separate indexes. Each starts with 256 buckets,
grows above two live handles per bucket on average and shrinks when the
load falls to one handle per four buckets. Resizing keeps task addresses
stable, including active waits. A failed resize leaves the current index
usable. Retained futures still occupy memory until collected or drained.

With no hard memory limit, nested forks and large sets of live tasks
can share pages of 16 task records. The registry switches external
submissions to pages at 256 live tasks and back at 128. Empty pages
are released immediately. A retained task can pin the remaining slots
on its page. With a byte limit each record is charged individually.
The scheduler avoids sending another wakeup when queued work already
covers all idle workers.

Only the owner of an individual join or the current group drain may wait
for a result. Completion and cancellation of queued work wake that waiter
directly. Requesting cancellation of a running job does not publish an
early result. Its waiter stays registered until the worker returns.

The pool starts with no threads. Its first submission starts one worker.
Each subsequent submission can add one worker when the existing workers
are busy or needed by queued jobs. Workers remain available for reuse
until the process exits. Sequential submissions with an await between
them normally use one worker. See [resource limits](RESOURCES.md)
for automatic sizing, shared capacity with I/O and overrides.

## Cooperative execution

A queued task may call `async::reschedule(next)` and return. On success
its current result is ignored. The same future, group, task identity and
cancellation request survive. After normal cleanup the worker publishes
the next invocation at the tail of the shared FIFO. It can run on a
different worker. Only the i64 argument crosses steps. Do not retain local
addresses or hold thread-affine resources across steps.

```larp
task countdown(n: i64) -> i64 {
    when n == 0 { give 42; }
    when async::reschedule(n - 1) { give 0; }
    give -1;
}
```

A second request within a step returns false. So do requests outside
the pool or inside synchronous inline children. Cancellation before
redispatch discards the next step and await returns an error. A worker
joining or draining a queued child may execute all its steps directly
without growing the call stack. Do not depend on sibling execution order.

`async::yield_now()` instead runs one queued step on the same thread
and returns true after restoring the current task's region and identity.
It returns false outside pooled work, at 32 nested handoffs, or if no
work can be claimed. A blocking step can delay the caller indefinitely.
Neither operation automatically transforms blocking calls into continuations.

With one worker, a parent awaiting its queued child can run it directly.
If a parent instead blocks on a channel waiting for a message from that
child, there is no second worker to send it. Choose a limit that leaves
enough workers for your blocking protocols. Operating system resource
limits can also prevent the pool from reaching its configured maximum.

The runtime rejects a `thread::join` or `async::await` that would close a
cycle of synchronous waits. This includes mixed chains of dedicated threads
and pool jobs, and a child awaiting its inline caller. The rejected call
returns `Err` without claiming or consuming the target. An existing waiter
retains its claim. Polling does not establish a dependency.

This check covers joins and inline calls. Blocking on channels, mutexes,
semaphores or I/O can still deadlock. The pool can starve when every worker
waits for a dedicated thread which in turn waits for queued work.

[This example](../examples/scheduled.larp) sends a value across a bounded
`std.channel` queue. Multiple producers and consumers may share the channel
ID. `send` waits for space, `receive` waits for data. `try_send` and
`try_receive` return an error if they would block. `close` wakes waiters and
prevents more sends. Drain the queue and call `release` after all users finish.
A channel holds between 1 and 16,777,216 i64 values.

## Cancelling pool jobs

Call `async::cancel(job)` to request cancellation. The first accepted request
returns `Ok(true)`. Repeating a request or requesting cancellation after the
job finished returns `Ok(false)`. Dedicated threads and consumed handles
return `Err`. Cancellation never consumes a future. Always await it once,
even when the request succeeds.

The scheduler serializes cancellation and dispatch under one lock.

- If the task is still queued, its body never runs. Polling reports ready
  and awaiting consumes the future with `Err("task cancelled before execution")`.
- If a worker has already taken the task, the task decides how to finish.
  `async::cancel_requested()` returns true in the task and in inline children.
  Release resources and return an application-defined result at a safe
  checkpoint. Awaiting returns that result, even if the request arrived
  after the last checkpoint.

```larp
use std.async;

task count_steps(limit: i64) -> i64 {
    vary completed = 0;
    cycle completed < limit {
        when async::cancel_requested() { give completed; }
        completed <- completed + 1;
    }
    give completed;
}
```

Cancellation does not interrupt blocking calls. For a worker waiting to
receive from a channel, arrange to close the channel as part of shutdown.
The [scheduler tests](../tests/integration/scheduling.py) cover queue
removal, repeated requests, inline children and preserving completed results.

## Task groups

Use a group when several pool jobs must finish before their caller releases
shared resources. One coordinator owns the final wait. Other threads may
submit jobs or request cancellation through copies of the group handle.

| Operation | Return type | Behavior |
| --- | --- | --- |
| `async::group()` | `Result[Group, text]` | Create an empty group. |
| `async::spawn_in(worker, n, group)` | `Result[Future, text]` | Register a job before dispatch. Both compilers check the worker signature. |
| `async::fork_in(worker, n, group)` | `Result[Future, text]` | Register a queued job, even when called by a worker. |
| `async::cancel_group(group)` | `Result[i64, text]` | Stop accepting jobs and return the number of new cancellation requests. Repeating the request returns zero while the group exists. |
| `async::finish(group)` | `Result[i64, text]` | Stop accepting jobs, wait for the remaining members, discard their results, release the group and return the number of futures consumed. |

Collect individual results with `async::await` before calling `finish`.
Each such join removes its member, including a skipped job that returns
the cancellation error. A successful `finish` invalidates every copy of
the group and its remaining futures. Finish empty and cancelled groups too.
Group cleanup is explicit, including on early returns.

```larp
use std.async;

task twice(n: i64) -> i64 { give n * 2; }

task calculate(g: async::Group) -> Result[i64, text] {
    bind a = async::spawn_in(twice, 10, g)?;
    bind b = async::spawn_in(twice, 11, g)?;
    give Ok(async::await(a)? + async::await(b)?);
}

task run() -> Result[i64, text] {
    bind g = async::group()?;
    bind outcome = calculate(g);
    match outcome {
        Err(msg) {
            bind requested = async::cancel_group(g);
            bind drained = async::finish(g)?;
            give Err(msg);
        }
        Ok(total) {
            bind drained = async::finish(g)?;
            give Ok(total);
        }
    }
}

task main() -> i64 {
    match run() {
        Ok(n) { show n; give 0; }
        Err(msg) { show msg; give 1; }
    }
}
```

Submission and sealing share a lock. A racing submission either joins the
group before the seal or fails without dispatch. Coordinate submitters
before finishing if they need to collect individual results. A finish
already in progress refuses competing joins, polls and another finish.
Cancellation remains available during the wait. If an individual join
already owns a member, finish fails and leaves that join intact. A member
cannot finish its own group. A rejected cyclic wait consumes no futures.
If the cycle arose after the wait started, the group stays sealed and its
owner can retry after the dependency is resolved.

Cancellation follows the same queued and running rules as individual jobs.
An inline child sees a parent's cancellation request. Nested submissions
only join a group when explicitly passed to `spawn_in` or `fork_in`. A waiting pool
worker may run a queued group member itself. Such a helper does not pass
its own cancellation request to the unrelated job. Blocking calls still
require an application shutdown protocol. The group does not manage
dedicated threads or file and network operations.

## Work stealing and scoped groups

`fork_in` queues work on the submitting pool worker's deque. The owner
prefers the newest job. Idle workers steal the oldest job, and external
submissions enter a shared FIFO. After eight local selections the worker
checks queues in rotation, including its own oldest job. Selection,
cancellation and removal use the registry lock. Execution order is not
guaranteed. The queue is shared safely but still has a single lock.

A pool worker awaiting a queued future can claim and execute it directly.
The same applies when finishing a group. Forked jobs have independent
cancellation tokens. Cancel their group explicitly if its parent is
cancelled. Executing a child while waiting uses the current native stack.
Blocking I/O and channel waits still occupy a worker.

The native compiler supports `std.scoped` with typed callbacks. For example,
the following code waits for both results and returns 42.

```larp
use std.async;
use std.scoped;

task twice(x: i64) -> i64 { give x * 2; }
task main() -> i64 {
    bind compute = task(g: async::Group) -> Result[i64, text] {
        bind left = async::fork_in(twice, 10, g)?;
        bind right = async::fork_in(twice, 11, g)?;
        give Ok(async::await(left)? + async::await(right)?);
    };
    match scoped::run(compute) {
        Ok(n) { show n; give 0; }
        Err(msg) { show msg; give 1; }
    }
}
```

The callback can submit work and collect individual futures. Leave the final
`finish` to `scoped::run`. A successful callback waits for uncollected jobs
and discards their results. An error requests cancellation first, then waits
for them and propagates the callback error. A cleanup error takes precedence.
Never race another join or finish against scope exit. A competing claim or
cycle can prevent cleanup and returns an error. Group handles remain copyable,
and successful cleanup invalidates all copies. A task that ignores a request
can delay exit indefinitely. This API does not cover abrupt process exits.
The seed compiler supports `fork_in` with manual group cleanup.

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
`async::spawn`. A dedicated thread runs until its worker returns. Runtime
errors in a worker are not converted into typed results.

## Counting semaphores

`sync::semaphore(initial, limit)` creates a shared handle. The limit must be
positive and the initial free count must be between zero and the limit.
`sync::acquire(s)` consumes one permit or blocks the calling thread.
`sync::try_acquire(s)` returns `Ok(false)` when no permit is available.
`sync::release(s)` grants a permit to the oldest queued waiter, or increments
the free count. Releasing above the limit returns an error. FIFO describes
permit assignment, not the order in which the OS resumes threads.

`sync::waiting(s)` is a snapshot. Use `sync::shutdown(s)` once to invalidate
all copies and wake unserved waiters with an error. A permit already granted
is not revoked. Cancellation of a pool job cannot interrupt a blocking
acquire. Keep a thread available to release or shut down the semaphore,
especially when several jobs share a bounded pool.
