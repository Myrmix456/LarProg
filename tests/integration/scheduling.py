"""Lightweight jobs, bounded channels and lifetime boundaries."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
root = Path(__file__).resolve().parents[2]

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "pool.larp"

    def run(code, expected, mode="larprog"):
        src.write_text(code, encoding="utf8")
        p = sp.run([larc, "run", src, "--compiler=" + mode, "-O2"],
                   cwd=work, text=True, capture_output=True, timeout=90)
        assert not p.returncode and p.stdout.strip() == expected, p

    def reject(code, error):
        src.write_text(code, encoding="utf8")
        p = sp.run([larc, "check", src], cwd=work, capture_output=True, text=True, timeout=30)
        assert p.returncode == 1 and error in p.stderr, p

    for mode in ("c", "larprog"):
        run((root / "examples/scheduled.larp").read_text(encoding="utf8"), "42", mode)
    run("""
use std.async;
use std.thread;
use std.channel;
task double(n: i64) -> i64 { give n * 2; }
task child(n: i64) -> i64 {
    match async::spawn(double, n) {
        Ok(job) {
            match async::await(job) { Ok(k) { give k; } Err(reason) { give -1; } }
        }
        Err(msg) { give -2; }
    }
}
task producer(id: i64) -> i64 {
    match channel::send(channel::Channel(id), 99) {
        Ok(ok) { give 1; } Err(msg) { give 0; }
    }
}
task test() -> Result[i64, text] {
    vary ids = heap(1500);
    vary i = 0;
    cycle i < len(ids) {
        bind f = async::spawn(child, i)?;
        ids[i] <- f.worker.id;
        i <- i + 1;
    }
    cycle i > 0 {
        i <- i - 1;
        bind f = async::future(thread::Thread(ids[i]));
        when async::await(f)? != i * 2 { give Err("bad result"); }
        match async::await(f) { Ok(n) { give Err("stale handle"); } Err(e) {} }
    }
    bind c = channel::bounded(1)?;
    match channel::try_receive(c) { Ok(n) { give Err("empty"); } Err(msg) {} }
    bind a = channel::send(c, -7)?;
    match channel::try_send(c, 9) { Ok(n) { give Err("overflow"); } Err(msg) {} }
    bind sender = async::spawn(producer, c.id)?;
    when channel::receive(c)? != -7 { give Err("ordering"); }
    when async::await(sender)? != 1 { give Err("missing send"); }
    bind done = channel::close(c)?;
    match channel::release(c) { Ok(n) { give Err("lost data"); } Err(msg) {} }
    bind result = channel::receive(c)?;
    bind released = channel::release(c)?;
    match channel::close(c) { Ok(n) { give Err("double close"); } Err(msg) {} }
    give Ok(result);
}
task main() -> i64 {
    match test() { Ok(n) { show n; give 0; } Err(reason) { show reason; give 1; } }
}
""", "99")

    # Hold every pool worker. No timeout or scheduling assumption is required
    # to cancel work in the middle, front and back of the waiting queue.
    cancellation = """
use std.async;
use std.thread;
use std.channel;
use std.sync;
task gated(id: i64) -> i64 {
    match sync::load(sync::Mutex(id)) { Ok(n) { give n; } Err(reason) { give -1; } }
}
task mark(id: i64) -> i64 {
    match sync::add(sync::Mutex(id), 1) { Ok(n) { give n; } Err(reason) { give -1; } }
}
task observe(id: i64) -> i64 {
    match channel::send(channel::Channel(id), 7) { Ok(sent) {} Err(reason) { give -1; } }
    cycle !async::cancel_requested() {}
    give 42;
}
task nested(id: i64) -> i64 {
    match async::spawn(observe, id) {
        Err(msg) { give -2; }
        Ok(child) {
            match async::await(child) { Ok(n) { give n; } Err(msg) { give -3; } }
        }
    }
}
task skip(f: async::Future) -> Result[bool, text] {
    when !async::cancel(f)? { give Err("missed pending job"); }
    when async::cancel(f)? { give Err("double cancel"); }
    when !async::poll(f)? { give Err("cancelled job still pending"); }
    match async::await(f) {
        Ok(n) { give Err("cancelled job returned a value"); }
        Err(msg) { when msg != "task cancelled before execution" { give Err(msg); } }
    }
    match async::cancel(f) { Ok(b) { give Err("stale cancellation"); } Err(reason) {} }
    give Ok(true);
}
task test() -> Result[i64, text] {
    bind gate = sync::mutex(9)?;
    bind count = sync::mutex(0)?;
    bind locked = sync::lock(gate)?;
    bind a = async::spawn(gated, gate.id)?;
    bind b = async::spawn(gated, gate.id)?;
    bind c = async::spawn(gated, gate.id)?;
    bind d = async::spawn(gated, gate.id)?;
    bind first = async::spawn(mark, count.id)?;
    bind second = async::spawn(mark, count.id)?;
    bind last = async::spawn(mark, count.id)?;
    bind x = skip(second)?;
    bind y = skip(last)?;
    bind z = skip(first)?;
    bind survivor = async::spawn(mark, count.id)?;
    bind unlocked = sync::unlock(gate)?;
    when async::await(a)? + async::await(b)? + async::await(c)? + async::await(d)? != 36 {
        give Err("unrelated task lost");
    }
    cycle !async::poll(survivor)? {}
    when async::cancel(survivor)? { give Err("lost completed result"); }
    when async::await(survivor)? != 1 { give Err("cancelled job executed"); }
    bind dedicated = async::future(thread::spawn(gated, gate.id)?);
    match async::cancel(dedicated) { Ok(n) { give Err("dedicated cancellation"); } Err(msg) {} }
    when async::await(dedicated)? != 9 { give Err("lost dedicated thread"); }
    bind freed = sync::close(gate)?;
    bind final = sync::close(count)?;
    bind ready = channel::bounded(1)?;
    bind work = async::spawn(nested, ready.id)?;
    when channel::receive(ready)? != 7 { give Err("invalid ready"); }
    when !async::cancel(work)? { give Err("request rejected"); }
    bind result = async::await(work)?;
    bind closed = channel::close(ready)?;
    bind released = channel::release(ready)?;
    when async::cancel_requested() { give Err("leaked cancellation"); }
    give Ok(result);
}
task main() -> i64 {
    // Reuse the same workers and cycle through the handle registry.
    // A cancelled task must never contaminate the next job.
    vary completed = 0;
    cycle completed < 128 {
        match test() {
            Ok(n) { when n != 42 { give 2; } }
            Err(reason) { show reason; give 1; }
        }
        completed <- completed + 1;
    }
    show completed;
    give 0;
}
"""
    for mode in ("c", "larprog"):
        run(cancellation, "128", mode)

    # Do not let the main thread claim a result until the workers resolve
    # the cycle themselves. A main-thread join would mask a deadlock.
    join_cycles = """
use std.async;
use std.thread;
use std.channel;
task attempt(id: i64) -> i64 {
    match async::await(async::future(thread::Thread(id))) {
        Err(msg) { give 41; }
        Ok(n) { give n + 1; }
    }
}
task peer(inbox: i64) -> i64 {
    match channel::receive(channel::Channel(inbox)) {
        Ok(id) { give attempt(id); }
        Err(msg) { give -1; }
    }
}
task middle(id: i64) -> i64 {
    match async::spawn(attempt, id) {
        Err(msg) { give -2; }
        Ok(child) { give attempt(child.worker.id); }
    }
}
task outer(inbox: i64) -> i64 {
    match channel::receive(channel::Channel(inbox)) {
        Err(msg) { give -3; }
        Ok(id) { give middle(id); }
    }
}
task start(pool: bool, inbox: i64) -> Result[thread::Thread, text] {
    when !pool { give thread::spawn(peer, inbox); }
    bind job = async::spawn(peer, inbox)?;
    give Ok(job.worker);
}
task finished(t: thread::Thread) -> bool {
    match thread::ready(t) { Ok(b) { give b; } Err(msg) { give false; } }
}
task test() -> Result[i64, text] {
    bind a = channel::bounded(1)?;
    bind b = channel::bounded(1)?;
    bind root = async::spawn(outer, a.id)?;
    bind sent = channel::send(a, root.worker.id)?;
    cycle !async::poll(root)? {}
    when async::await(root)? != 42 { give Err("ancestor join"); }
    vary i = 0;
    cycle i < 32 {
        bind x = start(i % 2 == 0, a.id)?;
        bind y = start(i % 4 < 2, b.id)?;
        bind left = channel::send(a, y.id)?;
        bind right = channel::send(b, x.id)?;
        cycle true {
            when finished(x) {
                when thread::join(x)? != 42 { give Err("left result"); }
                break;
            }
            when finished(y) {
                when thread::join(y)? != 42 { give Err("right result"); }
                break;
            }
        }
        match thread::join(x) { Ok(n) { give Err("left stale handle"); } Err(msg) {} }
        match thread::join(y) { Ok(n) { give Err("right stale handle"); } Err(msg) {} }
        i <- i + 1;
    }
    bind ac = channel::close(a)?;
    bind bc = channel::close(b)?;
    bind ar = channel::release(a)?;
    bind br = channel::release(b)?;
    give Ok(i);
}
task main() -> i64 {
    match test() { Ok(n) { show n; give 0; } Err(msg) { show msg; give 1; } }
}
"""
    for mode in ("c", "larprog"):
        run(join_cycles, "32", mode)

    permits = """
use std.async;
use std.sync;
task worker(id: i64) -> i64 {
    match sync::acquire(sync::Semaphore(id)) {
        Ok(done) { give 1; }
        Err(msg) { give -1; }
    }
}
task test() -> Result[i64, text] {
    match sync::semaphore(2, 1) { Ok(bad) { give Err("bad limit"); } Err(msg) {} }
    bind gate = sync::semaphore(1, 1)?;
    match sync::release(gate) { Ok(ok) { give Err("overflow"); } Err(msg) {} }
    when !sync::try_acquire(gate)? { give Err("initial permit"); }
    when sync::try_acquire(gate)? { give Err("underflow"); }
    bind first = async::spawn(worker, gate.id)?;
    cycle sync::waiting(gate)? != 1 {}
    bind second = async::spawn(worker, gate.id)?;
    cycle sync::waiting(gate)? != 2 {}
    bind third = async::spawn(worker, gate.id)?;
    cycle sync::waiting(gate)? != 3 {}
    bind grant = sync::release(gate)?;
    when sync::try_acquire(gate)? { give Err("stole permit"); }
    when sync::waiting(gate)? != 2 { give Err("handoff"); }
    bind closed = sync::shutdown(gate)?;
    when async::await(first)? != 1 { give Err("FIFO"); }
    when async::await(second)? != -1 { give Err("shutdown"); }
    when async::await(third)? != -1 { give Err("shutdown"); }
    match sync::try_acquire(gate) { Ok(ok) { give Err("stale handle"); } Err(msg) {} }
    match sync::shutdown(gate) { Ok(ok) { give Err("double shutdown"); } Err(msg) {} }
    give Ok(1);
}
task main() -> i64 {
    vary n = 0;
    cycle n < 64 {
        match test() { Ok(v) { n <- n + v; } Err(msg) { show msg; give 1; } }
    }
    show n;
    give 0;
}
"""
    for mode in ("c", "larprog"):
        run(permits, "64", mode)

    reject("use std.async; task main() -> i64 { bind f = async::spawn(123, 0); give 0; }", "E391")
    head = """
task read_pair(a: []i64, b: i64) -> i64 { give a[0] + b; }
task change(a: mut []i64) -> i64 { a[0] <- 5; give 0; }
task main() -> i64 { vary xs = heap(3); xs[0] <- 42;
"""
    end = "give 0; }"
    run(head + "bind v = edit(xs); show v[0]; free(xs);" + end, "42")
    run(head + "bind v = xs[:]; when true { show v[0]; } xs[0] <- 2;" + end, "42")
    reject(head + "bind v = xs[:]; free(xs); show v[0];" + end, "E407")
    reject(head + "bind v = xs[:]; bind r = v[:]; free(xs); show r[0];" + end, "E407")
    reject(head + "bind v = xs[:]; cycle true { show v[0]; xs[0] <- 2; }" + end, "E407")
    reject(head + "show read_pair(xs[:], change(edit(xs)));" + end, "E419")
    reject(head + "free(xs); free(xs);" + end, "E413")
    reject(head + "free(xs); show xs[1];" + end, "E413")
