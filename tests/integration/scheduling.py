"""Lightweight jobs, bounded channels and lifetime boundaries."""
from pathlib import Path
import os
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
root = Path(__file__).resolve().parents[2]

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "pool.larp"

    # Several blocking protocol tests intentionally occupy all four workers.
    # Keep them independent of the user's chosen limit.
    full_pool = dict(os.environ, LARPROG_WORKERS="4", LARPROG_MAX_THREADS="4")

    def run(code, expected, mode="larprog"):
        src.write_text(code, encoding="utf8")
        p = sp.run([larc, "run", src, "--compiler=" + mode, "-O2"],
                   cwd=work, env=full_pool, text=True, capture_output=True, timeout=90)
        assert not p.returncode and p.stdout.strip() == expected, p

    def reject(code, error, mode="larprog"):
        src.write_text(code, encoding="utf8")
        p = sp.run([larc, "check", src, "--compiler=" + mode], cwd=work,
                   capture_output=True, text=True, timeout=30)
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

    # Interleave two handle types and keep old generations while both
    # indexes repeatedly grow, shrink and return to inline storage.
    run("""
use std.async;
use std.resources;
task identity(n: i64) -> i64 { give n; }
task check() -> Result[i64, text] {
    vary groups = heap[async::Group](4097);
    vary jobs = heap[async::Future](4097);
    vary round = 0;
    bind baseline = resources::memory_used();
    cycle round < 3 {
        vary i = 0;
        cycle i < len(groups) {
            groups[i] <- async::group()?;
            jobs[i] <- async::spawn_in(identity, i, groups[i])?;
            i <- i + 1;
        }
        i <- 0;
        cycle i < len(groups) {
            bind slot = (i * 13) % len(groups);
            when i % 2 == 0 {
                when async::await(jobs[slot])? != slot { give Err("wrong generation"); }
            }
            when async::finish(groups[slot])? != i % 2 { give Err("wrong group"); }
            match async::poll(jobs[slot]) { Ok(v) { give Err("stale job"); } Err(msg) {} }
            match async::finish(groups[slot]) { Ok(n) { give Err("stale group"); } Err(msg) {} }
            i <- i + 1;
        }
        bind live = resources::memory_used() - baseline;
        when live != 0 { give Err("retained vacant task storage"); }
        round <- round + 1;
    }
    give Ok(round);
}
task main() -> i64 {
    match check() { Ok(n) { show n; give 0; } Err(msg) { show msg; give 1; } }
}
""", "3")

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

    groups = """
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
task drain(id: i64) -> i64 {
    match async::finish(async::Group(id)) { Ok(n) { give n; } Err(msg) { give -1; } }
}
task join_one(id: i64) -> i64 {
    match thread::join(thread::Thread(id)) { Ok(n) { give n; } Err(msg) { give -2; } }
}
task await_skipped(id: i64) -> i64 {
    match async::await(async::future(thread::Thread(id))) {
        Ok(n) { give -1; }
        Err(msg) {
            when msg == "task cancelled before execution" { give 1; }
            give -2;
        }
    }
}
task claimed(f: async::Future) -> bool {
    match async::poll(f) { Ok(ready) { give false; } Err(msg) { give true; } }
}
task test() -> Result[i64, text] {
    bind empty = async::group()?;
    when async::finish(empty)? != 0 { give Err("empty drain"); }
    match async::finish(empty) { Ok(n) { give Err("double drain"); } Err(msg) {} }
    match async::cancel_group(empty) { Ok(n) { give Err("stale group"); } Err(msg) {} }
    match async::spawn_in(mark, 0, async::Group(0)) { Ok(f) { give Err("null group"); } Err(msg) {} }
    bind group = async::group()?;
    bind others = async::group()?;
    bind count = sync::mutex(0)?;
    bind gate = sync::mutex(10)?;
    bind locked = sync::lock(gate)?;
    vary i = 0;
    cycle i < 4 {
        bind waiter = async::spawn_in(gated, gate.id, others)?;
        i <- i + 1;
    }
    bind a = async::spawn_in(mark, count.id, group)?;
    bind b = async::spawn_in(mark, count.id, group)?;
    bind c = async::spawn_in(mark, count.id, group)?;
    bind survivor = async::spawn_in(mark, count.id, others)?;
    when !async::cancel(b)? { give Err("individual cancel"); }
    when async::cancel_group(group)? != 2 { give Err("cancel count"); }
    when async::cancel_group(group)? != 0 { give Err("repeat cancel"); }
    match async::spawn_in(mark, count.id, group) { Ok(f) { give Err("sealed"); } Err(msg) {} }
    match async::await(b) {
        Ok(n) { give Err("skipped result"); }
        Err(msg) { when msg != "task cancelled before execution" { give Err(msg); } }
    }
    when async::finish(group)? != 2 { give Err("wrong remaining count"); }
    when !claimed(a) { give Err("stale future"); }
    match async::await(c) { Ok(n) { give Err("consumed twice"); } Err(msg) {} }
    // Keep all workers gated. Register independent waiters in order, then
    // wake the newer one first. No unrelated completion can rescue a missed
    // notification before we join the corresponding dedicated thread.
    bind pending = async::group()?;
    bind single = async::spawn(mark, count.id)?;
    bind member = async::spawn_in(mark, count.id, pending)?;
    bind single_owner = thread::spawn(await_skipped, single.worker.id)?;
    cycle !claimed(single) {}
    bind group_owner = thread::spawn(drain, pending.id)?;
    cycle !claimed(member) {}
    when async::cancel_group(pending)? != 1 { give Err("missed queued group cancellation"); }
    when thread::join(group_owner)? != 1 { give Err("lost queued drain"); }
    when !async::cancel(single)? { give Err("missed queued cancellation"); }
    when thread::join(single_owner)? != 1 { give Err("lost queued await"); }
    bind unlocked = sync::unlock(gate)?;
    when async::await(survivor)? != 1 { give Err("wrong survivor"); }
    when async::finish(others)? != 4 { give Err("lost members"); }
    when sync::load(count)? != 1 { give Err("cancelled job ran"); }
    bind freed = sync::close(gate)?;
    bind final = sync::close(count)?;
    bind ready = channel::bounded(1)?;
    bind live = async::group()?;
    bind job = async::spawn_in(nested, ready.id, live)?;
    when channel::receive(ready)? != 7 { give Err("not started"); }
    bind finisher = thread::spawn(drain, live.id)?;
    cycle !claimed(job) {}
    match async::finish(live) { Ok(n) { give Err("second owner"); } Err(msg) {} }
    match async::spawn_in(mark, 0, live) { Ok(f) { give Err("draining submission"); } Err(msg) {} }
    when async::cancel_group(live)? != 1 { give Err("cancel while draining"); }
    when thread::join(finisher)? != 1 { give Err("missed drain"); }
    bind busy = async::group()?;
    bind work = async::spawn_in(observe, ready.id, busy)?;
    when channel::receive(ready)? != 7 { give Err("not ready"); }
    bind owner = thread::spawn(join_one, work.worker.id)?;
    cycle !claimed(work) {}
    match async::finish(busy) { Ok(n) { give Err("stole join"); } Err(msg) {} }
    when async::cancel_group(busy)? != 1 { give Err("missed live worker"); }
    when thread::join(owner)? != 42 { give Err("lost claimed result"); }
    when async::finish(busy)? != 0 { give Err("claimed member leaked"); }
    bind closed = channel::close(ready)?;
    bind released = channel::release(ready)?;
    bind self = async::group()?;
    bind me = async::spawn_in(drain, self.id, self)?;
    cycle !async::poll(me)? {}
    when async::cancel_group(self)? != 0 { give Err("completed member"); }
    when async::await(me)? != -1 { give Err("self drain"); }
    give async::finish(self);
}
task main() -> i64 {
    vary completed = 0;
    cycle completed < 64 {
        match test() {
            Ok(n) { when n != 0 { give 2; } }
            Err(reason) { show reason; give 1; }
        }
        completed <- completed + 1;
    }
    show completed;
    give 0;
}
"""
    for mode in ("c", "larprog"):
        run(groups, "64", mode)

    # Three workers are blocked and a fourth is cancelled before it drains
    # an unrelated group. The queued job must run on that fourth worker
    # without inheriting the waiter's cancellation token.
    group_load = """
use std.async;
use std.sync;
use std.channel;
use std.thread;
task gated(id: i64) -> i64 {
    match sync::load(sync::Mutex(id)) { Ok(n) { give n; } Err(reason) { give -1; } }
}
task inc(id: i64) -> i64 {
    when async::cancel_requested() { give -1; }
    match sync::add(sync::Mutex(id), 1) { Ok(n) { give n; } Err(reason) { give -2; } }
}
task help(id: i64) -> i64 {
    match channel::send(channel::Channel(id), 42) { Ok(ok) {} Err(msg) { give -4; } }
    cycle !async::cancel_requested() {}
    match channel::receive(channel::Channel(id)) {
        Err(msg) { give -1; }
        Ok(group) {
            match async::finish(async::Group(group)) {
                Err(msg) { give -2; }
                Ok(n) { when !async::cancel_requested() { give -3; } give n; }
            }
        }
    }
}
task value(n: i64) -> i64 { give n; }
task submit(id: i64) -> i64 {
    vary n = 0;
    cycle n < 128 {
        match async::spawn_in(value, n, async::Group(id)) {
            Ok(job) { n <- n + 1; }
            Err(msg) { give n; }
        }
    }
    give n;
}
task test() -> Result[i64, text] {
    bind gate = sync::mutex(1)?;
    bind count = sync::mutex(0)?;
    bind queue = channel::bounded(1)?;
    bind locked = sync::lock(gate)?;
    bind waiting = async::group()?;
    bind a = async::spawn_in(gated, gate.id, waiting)?;
    bind b = async::spawn_in(gated, gate.id, waiting)?;
    bind c = async::spawn_in(gated, gate.id, waiting)?;
    bind waiter = async::spawn(help, queue.id)?;
    // Wait until help has been dispatched so cancellation cannot skip it.
    when channel::receive(queue)? != 42 { give Err("helper failed to start"); }
    bind workers = async::group()?;
    bind child = async::spawn_in(inc, count.id, workers)?;
    when async::poll(child)? { give Err("queued child ran early"); }
    when !async::cancel(waiter)? { give Err("cannot cancel helper"); }
    bind sent = channel::send(queue, workers.id)?;
    when async::await(waiter)? != 1 { give Err("missed queued child"); }
    when sync::load(count)? != 1 { give Err("inherited unrelated cancellation"); }
    bind unlocked = sync::unlock(gate)?;
    when async::finish(waiting)? != 3 { give Err("wrong waiting group"); }
    bind freed = sync::close(gate)?;
    bind final = sync::close(count)?;
    bind closed = channel::close(queue)?;
    bind released = channel::release(queue)?;
    bind large = async::group()?;
    vary n = 0;
    cycle n < 4096 {
        bind job = async::spawn_in(value, n, large)?;
        when n % 4 == 0 {
            when async::await(job)? != n { give Err("wrong individual value"); }
        }
        n <- n + 1;
    }
    when async::finish(large)? != 3072 { give Err("wrong batch count"); }
    vary i = 0;
    cycle i < 64 {
        bind race = async::group()?;
        bind producer = thread::spawn(submit, race.id)?;
        bind cancelled = async::cancel_group(race)?;
        bind accepted = thread::join(producer)?;
        when async::finish(race)? != accepted { give Err("lost racing submission"); }
        i <- i + 1;
    }
    give Ok(n);
}
task main() -> i64 {
    match test() { Ok(n) { show n; give 0; } Err(reason) { show reason; give 1; } }
}
"""
    for mode in ("c", "larprog"):
        run(group_load, "4096", mode)

    # A two-way handshake distinguishes an actual steal from both inline
    # execution (the request is not sent yet) and await-only assistance
    # (the parent needs the reply before it even attempts to await).
    forks = """
use std.async;
use std.sync;
use std.channel;
task reply(id: i64) -> i64 {
    match channel::receive(channel::Channel(id)) {
        Err(msg) { give -1; }
        Ok(mailbox) {
            match channel::send(channel::Channel(mailbox), 41) {
                Ok(ok) { give 1; }
                Err(msg) { give -2; }
            }
        }
    }
}
task handshake() -> Result[i64, text] {
    bind request = channel::bounded(1)?;
    bind answer = channel::bounded(1)?;
    bind group = async::group()?;
    bind child = async::fork_in(reply, request.id, group)?;
    bind sent = channel::send(request, answer.id)?;
    bind value = channel::receive(answer)?;
    bind joined = async::await(child)?;
    when async::finish(group)? != 0 { give Err("stolen result remained in group"); }
    bind a = channel::close(request)?;
    bind b = channel::close(answer)?;
    bind c = channel::release(request)?;
    bind d = channel::release(answer)?;
    give Ok(value + joined);
}
task hold(id: i64) -> i64 {
    match sync::acquire(sync::Semaphore(id)) { Ok(ok) { give 1; } Err(msg) { give -1; } }
}
task increment(id: i64) -> i64 {
    match sync::add(sync::Mutex(id), 1) { Ok(n) { give n; } Err(msg) { give -1; } }
}
task fork_in(n: i64) -> i64 { give n; }
task saturated() -> Result[i64, text] {
    bind count = sync::mutex(0)?;
    bind group = async::group()?;
    bind a = async::fork_in(increment, count.id, group)?;
    bind b = async::fork_in(increment, count.id, group)?;
    bind c = async::fork_in(increment, count.id, group)?;
    bind d = async::fork_in(increment, count.id, group)?;
    when async::poll(a)? { give Err("fork ran inline"); }
    when !async::cancel(b)? { give Err("queued cancellation"); }
    match async::await(b) {
        Ok(n) { give Err("cancelled child ran"); }
        Err(msg) { when msg != "task cancelled before execution" { give Err(msg); } }
    }
    when async::await(c)? != 1 { give Err("await failed to help"); }
    when async::finish(group)? != 2 { give Err("drain failed to help"); }
    match async::poll(d) { Ok(x) { give Err("drained child live"); } Err(msg) {} }
    match async::fork_in(increment, count.id, group) {
        Ok(job) { give Err("accepted stale group"); } Err(msg) {}
    }
    bind sealed = async::group()?;
    bind first = async::fork_in(increment, count.id, sealed)?;
    bind last = async::fork_in(increment, count.id, sealed)?;
    when async::cancel_group(sealed)? != 2 { give Err("group cancellation"); }
    when async::finish(sealed)? != 2 { give Err("lost cancelled tasks"); }
    when sync::load(count)? != 3 { give Err("lost or duplicated task"); }
    bind closed = sync::close(count)?;
    give Ok(fork_in(42));
}
task parent(phase: i64) -> i64 {
    when phase == 0 {
        match handshake() { Ok(n) { give n; } Err(msg) { show msg; give -1; } }
    }
    match saturated() { Ok(n) { give n; } Err(msg) { show msg; give -1; } }
}
task test() -> Result[i64, text] {
    match async::fork_in(fork_in, 0, async::Group(0)) {
        Ok(job) { give Err("accepted null group"); } Err(msg) {}
    }
    bind external = async::group()?;
    bind top = async::fork_in(fork_in, 42, external)?;
    when async::await(top)? != 42 { give Err("external submission"); }
    when async::finish(external)? != 0 { give Err("external child leaked"); }
    bind gate = sync::semaphore(0, 3)?;
    bind waiting = async::group()?;
    bind capacity = read();
    vary held = 0;
    cycle held < capacity - 2 {
        bind blocked = async::spawn_in(hold, gate.id, waiting)?;
        held <- held + 1;
    }
    cycle sync::waiting(gate)? != held {}
    vary i = 0;
    when capacity > 1 {
        cycle i < 64 {
            bind job = async::spawn(parent, 0)?;
            when async::await(job)? != 42 { give Err("steal failed"); }
            i <- i + 1;
        }
        bind last = async::spawn_in(hold, gate.id, waiting)?;
        held <- held + 1;
        cycle sync::waiting(gate)? != held {}
    }
    cycle i < 128 {
        bind job = async::spawn(parent, 1)?;
        when async::await(job)? != 42 { give Err("saturated pool"); }
        i <- i + 1;
    }
    bind closed = sync::shutdown(gate)?;
    when async::finish(waiting)? != held { give Err("lost waiting tasks"); }
    give Ok(i);
}
task main() -> i64 {
    match test() { Ok(n) { show n; give 0; } Err(reason) { show reason; give 1; } }
}
"""
    for mode in ("c", "larprog"):
        src.write_text(forks, encoding="utf8")
        sp.run([larc, "build", src, "--compiler=" + mode, "-O2"],
               cwd=work, timeout=90, check=True)
        for setting, capacity in ((None, 4), ("1", 1), ("2", 2), ("3", 3), ("4", 4),
                                  ("5", 5), ("0", 4), ("257", 4), ("1x", 4), ("", 4)):
            # Bound automatic sizing on hosts with more than four CPUs.
            env = dict(os.environ, LARPROG_MAX_THREADS=str(max(4, capacity)))
            if setting is None:
                env.pop("LARPROG_WORKERS", None)
            else:
                env["LARPROG_WORKERS"] = setting
            result = sp.run([src.with_suffix(larc.suffix)], cwd=work, env=env,
                            input=f"{capacity}\n", capture_output=True, text=True, timeout=30)
            assert (result.returncode, result.stdout, result.stderr) == (0, "128\n", ""), (mode, setting, result)
        reject("task fork_in(n: i64) -> i64 { give n; } task f(x: i64) -> i64 { give x; } "
               "task main() -> i64 { give fork_in(f); }", "E302", mode)
        for worker in ("123", "bad"):
            reject("use std.async; task bad(x: text) -> i64 { give 1; } "
                   "task main() -> i64 { bind f = async::fork_in(" + worker +
                   ", 0, async::Group(0)); give 0; }", "E391", mode)

    # A scheduler entry point needs a checked task argument on every call.
    # Partial application would erase that constraint from the closure type.
    for module, wrapper in (("thread", "spawn"), ("async", "spawn"),
                            ("async", "spawn_in"), ("async", "fork_in")):
        reject(f"use std.{module}; task main() -> i64 {{ "
               f"bind submit = closure({module}::{wrapper}); give 0; }}", "E391")
    run("task larstd_fork_in() -> i64 { give 0; } "
        "task fork_in(x: i64) -> i64 { give x; } "
        "task main() -> i64 { bind f = closure(fork_in); show f(42); give 0; }", "42")

    # The scoped callback returns before outstanding children. An error
    # must cancel a running child and wait for its final observable write.
    run("""
use std.async;
use std.scoped;
use std.sync;
task observe(id: i64) -> i64 {
    match sync::store(sync::Mutex(id), 1) { Ok(x) {} Err(e) { give -1; } }
    cycle !async::cancel_requested() {}
    match sync::store(sync::Mutex(id), 2) { Ok(x) { give 0; } Err(e) { give -2; } }
}
task add_one(id: i64) -> i64 {
    match sync::add(sync::Mutex(id), 1) { Ok(n) { give n; } Err(e) { give -1; } }
}
task fail() -> Result[i64, text] { give Err("body"); }
task test() -> Result[i64, text] {
    bind cell = sync::mutex(0)?;
    defer sync::close(cell);
    vary saved = async::Group(0);
    bind success = task(g: async::Group) -> Result[text, text] {
        saved <- g;
        vary i = 0;
        cycle i < 128 {
            bind f = async::fork_in(add_one, cell.id, g)?;
            i <- i + 1;
        }
        give Ok("scoped");
    };
    when scoped::run(success)? != "scoped" { give Err("wrong result"); }
    when sync::load(cell)? != 128 { give Err("early return"); }
    match async::finish(saved) { Ok(n) { give Err("live scope"); } Err(e) {} }
    bind reset = sync::store(cell, 0)?;
    bind failure = task(g: async::Group) -> Result[i64, text] {
        saved <- g;
        bind f = async::fork_in(observe, cell.id, g)?;
        cycle sync::load(cell)? != 1 {}
        bind value = fail()?;
        give Ok(value);
    };
    match scoped::run(failure) {
        Ok(n) { give Err("lost error"); }
        Err(e) { when e != "body" { give Err(e); } }
    }
    when sync::load(cell)? != 2 { give Err("cancel not drained"); }
    match async::cancel_group(saved) { Ok(n) { give Err("live failed scope"); } Err(e) {} }
    bind invalid = task(g: async::Group) -> Result[i64, text] {
        bind n = async::finish(g)?;
        give Ok(1);
    };
    match scoped::run(invalid) { Ok(n) { give Err("undetected double drain"); } Err(e) {} }
    give Ok(42);
}
task main() -> i64 {
    match test() { Ok(n) { show n; give 0; } Err(msg) { show msg; give 1; } }
}
""", "42")

    # All four workers can have populated deques simultaneously. Consume
    # every result in reverse order, across many registry generations.
    nested = root / "benchmarks/fork_join.larp"
    result = sp.run([larc, "run", nested, "-O3"], cwd=work, env=full_pool, input="2000\n",
                    text=True, capture_output=True, timeout=120)
    assert (result.returncode, result.stdout, result.stderr) == (0, "2000\n", ""), result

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
    reject("use std.async; task main() -> i64 { bind f = async::spawn_in(123, 0, async::Group(0)); give 0; }", "E391")
    reject("use std.async; task bad(x: text) -> i64 { give 1; } task main() -> i64 { bind f = async::spawn_in(bad, 0, async::Group(0)); give 0; }", "E391")
    reject("task spawn_in(n: i64) -> i64 { give n; } task f(x: i64) -> i64 { give x; } task main() -> i64 { give spawn_in(f); }", "E302")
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
