"""Use a held mutex as a deterministic pending state for a thread future."""
from pathlib import Path
import subprocess
import sys
import tempfile

program = """
use std.async;
use std.thread;
use std.sync;

task fetch(id: i64) -> i64 {
    match sync::load(sync::Mutex(id)) {
        Ok(n) { give n; }
        Err(msg) { give -1; }
    }
}

task run() -> Result[i64, text] {
    bind gate = sync::mutex(42)?;
    bind held = sync::lock(gate)?;
    bind a = async::future(thread::spawn(fetch, gate.id)?);
    when async::poll(a)? { give Err("worker passed a locked mutex"); }
    bind released = sync::unlock(gate)?;
    vary done = false;
    cycle !done { done <- async::poll(a)?; }
    when !async::poll(a)? { give Err("poll consumed the result"); }
    bind first = async::await(a)?;

    bind held_again = sync::lock(gate)?;
    bind b = async::future(thread::spawn(fetch, gate.id)?);
    when async::poll(b)? { give Err("reused slot was already ready"); }
    match async::poll(a) {
        Ok(value) { give Err("stale handle worked"); }
        Err(msg) {}
    }
    match async::await(a) {
        Ok(value) { give Err("second await worked"); }
        Err(msg) {}
    }
    bind released_again = sync::unlock(gate)?;
    bind second = async::await(b)?;
    bind closed = sync::close(gate)?;
    give Ok(first + second);
}

task main() -> i64 {
    match run() {
        Ok(n) { show n; give 0; }
        Err(reason) { show reason; give 1; }
    }
}
"""

larc = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "futures.larp"
    src.write_text(program, encoding="utf8")
    for mode in ("c", "larprog"):
        build = subprocess.run([larc, "build", src, f"--compiler={mode}", "-O3"],
                               cwd=work, capture_output=True, timeout=180)
        assert build.returncode == 0, build
        exe = work / ("futures.exe" if sys.platform == "win32" else "futures")
        for _ in range(5):
            p = subprocess.run([exe], cwd=work, capture_output=True, timeout=15)
            assert p.returncode == 0 and p.stdout.splitlines() == [b"84"], p
