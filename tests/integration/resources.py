"""Verify resource budgets and cooperative execution in fresh processes."""
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile


larc = Path(sys.argv[1]).resolve()
program = """
use std.aio;
use std.channel;
use std.async;
use std.resources;
use std.sync;

task block(id: i64) -> i64 {
    match sync::acquire(sync::Semaphore(id)) {
        Ok(granted) { give 1; }
        Err(msg) { give -1; }
    }
}

task identity(n: i64) -> i64 { give n; }

task saturate(total: i64, compute: i64, io: i64) -> Result[i64, text] {
    when resources::limit() != total { give Err("wrong thread limit"); }
    when resources::workers() != 0 { give Err("eager worker allocation"); }
    when io == 1 {
        bind file = aio::read_file("input.txt")?;
        bind loaded = aio::await(file)?;
        when loaded.data != "ok" { give Err("wrong file"); }
        when aio::workers() != 1 { give Err("missing IO worker"); }
        when resources::workers() != 1 { give Err("untracked IO worker"); }
    }
    bind gate = sync::semaphore(0, compute)?;
    bind waiting = async::group()?;
    vary i = 0;
    cycle i < compute {
        bind item = async::spawn_in(block, gate.id, waiting)?;
        i <- i + 1;
    }
    // Every worker must reach the barrier before any one may return.
    cycle sync::waiting(gate)? != compute {}
    bind pending = async::spawn(identity, 42)?;
    when resources::workers() != compute + io { give Err("wrong live worker count"); }
    when async::poll(pending)? { give Err("exceeded worker limit"); }
    bind closed = sync::shutdown(gate)?;
    when async::finish(waiting)? != compute { give Err("lost blocked worker"); }
    give async::await(pending);
}

task child(n: i64) -> i64 {
    when async::yield_now() { give -1; }
    give n + 1;
}

task resume(n: i64) -> Result[i64, text] {
    bind group = async::group()?;
    vary data = heap[i64](8, n);
    bind job = async::fork_in(child, data[0], group)?;
    when async::poll(job)? { give Err("child not queued"); }
    when !async::yield_now() { give Err("missed queued child"); }
    when !async::poll(job)? { give Err("child not complete after yield"); }
    when async::yield_now() { give Err("yielded twice"); }
    bind value = async::await(job)?;
    when async::finish(group)? != 0 { give Err("child still registered"); }
    when resources::workers() != 1 { give Err("unexpected extra worker"); }
    give Ok(value + data[7]);
}

task parent(n: i64) -> i64 {
    match resume(n) { Ok(k) { give k; } Err(msg) { show msg; give -1; } }
}

task memory(n: i64) -> Result[i64, text] {
    when resources::memory_limit() != 1048576 { give Err("wrong memory limit"); }
    bind before = resources::memory_used();
    vary data = heap[i64](n, 17);
    bind during = resources::memory_used();
    when during < before + n * 8 { give Err("untracked buffer"); }
    when during > resources::memory_limit() { give Err("memory limit exceeded"); }
    bind value = data[n - 1];
    free(data);
    when resources::memory_used() != before { give Err("buffer not released"); }
    when resources::memory_peak() < during { give Err("lost peak"); }
    give Ok(value);
}

task step(n: i64) -> i64 {
    when n == 0 { give 42; }
    when !async::reschedule(n - 1) { give -1; }
    when async::reschedule(0) { give -2; }
    give 99;
}

task producer(id: i64) -> i64 {
    match channel::send(channel::Channel(id), 42) {
        Ok(ok) { give 1; }
        Err(msg) { give -1; }
    }
}

task consumer(id: i64) -> i64 {
    match channel::try_receive(channel::Channel(id)) {
        Ok(value) { give value; }
        Err(msg) {
            when async::reschedule(id) { give 0; }
            give -1;
        }
    }
}

task steps(n: i64) -> Result[i64, text] {
    bind group = async::group()?;
    bind job = async::fork_in(step, n, group)?;
    when !async::yield_now() { give Err("missing step"); }
    when async::poll(job)? { give Err("published intermediate result"); }
    bind result = async::await(job)?;
    bind pending = async::fork_in(step, n, group)?;
    when !async::yield_now() { give Err("missing pending"); }
    when !async::cancel(pending)? { give Err("cancel failed"); }
    match async::await(pending) {
        Ok(v) { give Err("resumed after cancellation"); }
        Err(msg) {}
    }
    bind pipe = channel::bounded(1)?;
    bind sender = async::fork_in(producer, pipe.id, group)?;
    bind receiver = async::fork_in(consumer, pipe.id, group)?;
    when async::await(receiver)? != 42 { give Err("starved producer"); }
    when async::await(sender)? != 1 { give Err("sender failed"); }
    bind closed = channel::close(pipe)?;
    bind released = channel::release(pipe)?;
    bind last = async::fork_in(step, n, group)?;
    when async::finish(group)? != 1 { give Err("drain failed"); }
    give Ok(result);
}

task nested(n: i64) -> i64 {
    match steps(n) { Ok(k) { give k; } Err(msg) { show msg; give -1; } }
}

task recover() -> Result[i64, text] {
    vary ids = heap[i64](24000, 0);
    vary i = 0;
    vary full = false;
    cycle !full {
        when i == 24000 { free(ids); give Err("missing limit"); }
        match async::group() {
            Ok(g) { ids[i] <- g.id; i <- i + 1; }
            Err(msg) { full <- true; }
        }
    }
    bind pressure = resources::pressure();
    cycle i > 0 {
        i <- i - 1;
        bind done = async::finish(async::Group(ids[i]))?;
    }
    free(ids);
    when !pressure { give Err("missing pressure"); }
    when resources::pressure() { give Err("pressure transition"); }
    bind fresh = async::group()?;
    give async::finish(fresh);
}

task test() -> Result[i64, text] {
    bind mode = read();
    when mode == 1 {
        bind total = read();
        bind compute = read();
        bind io = read();
        give saturate(total, compute, io);
    }
    when mode == 2 {
        when async::yield_now() { give Err("main yielded without work"); }
        bind job = async::spawn(parent, 21)?;
        give async::await(job);
    }
    when mode == 4 {
        when async::reschedule(1) { give Err("main resumed"); }
        bind job = async::spawn(nested, 100000)?;
        give async::await(job);
    }
    when mode == 5 {
        bind job = async::spawn(step, 100000)?;
        give async::await(job);
    }
    when mode == 6 { give recover(); }
    give memory(read());
}

task main() -> i64 {
    match test() { Ok(n) { show n; give 0; } Err(msg) { show msg; give 1; } }
}
"""

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    (work / "input.txt").write_bytes(b"ok")
    src = work / "limits.larp"
    src.write_text(program, encoding="utf8")
    executable = src.with_suffix(larc.suffix)
    clean = os.environ.copy()
    for key in ("LARPROG_WORKERS", "LARPROG_MAX_THREADS", "LARPROG_IO_WORKERS",
                "LARPROG_MEMORY_BYTES"):
        clean.pop(key, None)

    def run(values, workers, total, expected):
        env = dict(clean, LARPROG_WORKERS=str(workers), LARPROG_MAX_THREADS=str(total),
                   LARPROG_IO_WORKERS="1", LARPROG_MEMORY_BYTES="1048576")
        proc = sp.run([executable], input="".join(f"{n}\n" for n in values), cwd=work,
                      capture_output=True, timeout=30, text=True, env=env)
        if expected is None:
            assert proc.returncode == 2 and "memory" in proc.stderr.lower(), (mode, values, proc)
        else:
            assert (proc.returncode, proc.stdout, proc.stderr) == (
                0, f"{expected}\n", ""), (mode, values, proc)

    for mode in ("c", "larprog"):
        sp.run([larc, "build", src, "--compiler=" + mode, "-O2"], cwd=work,
               env=clean, timeout=120, check=True)
        # Test subsystem and global caps independently, then compete for
        # the last shared slot with a live worker in the file pool.
        run([1, 12, 8, 0], 8, 12, 42)
        run([1, 6, 6, 0], 256, 6, 42)
        run([1, 6, 5, 1], 12, 6, 42)
        run([2], 1, 1, 43)
        run([3, 65536], 1, 1, 17)
        run([3, 262144], 1, 1, None)
        run([4], 1, 1, 42)
        run([5], 2, 2, 42)
        run([6], 1, 1, 0)
