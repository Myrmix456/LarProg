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
