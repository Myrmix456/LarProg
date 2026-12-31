"""Lexical cleanup, including exceptional exits during registration."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

driver = Path(sys.argv[1]).resolve()
source = """
use std.stream;
use std.async;
extern "C" task record_event(n: i64) -> void;
extern "C" task last_event() -> i64;
record Event { n: i64; }
task report(e: Event) -> i64 { show e.n; give 0; }
task log(n: i64) -> i64 { show n; give n; }
task defer() -> i64 { show "end"; give 0; }
task pair[T](x: T, n: i64) -> T { show n; give x; }
task fail() -> Result[i64, text] { give Err("failed"); }
task early(ok: bool) -> Result[i64, text] {
    defer log(9);
    when ok { defer log(8); give Ok(log(7)); }
    defer log(fail()?);
    give Ok(0);
}
task worker(n: i64) -> i64 { give n + 1; }
task submit(group: async::Group) -> Result[i64, text] {
    defer async::finish(group);
    bind job = async::spawn_in(worker, 5, group)?;
    bind n = fail()?;
    give Ok(n);
}
task write() -> Result[stream::File, text] {
    bind f = stream::open("log.bin", "w")?;
    defer stream::close(f);
    bind size = stream::write(f, "done")?;
    give Ok(f);
}
task resources() -> Result[bool, text] {
    vary k = 0;
    cycle k < 300 {
        bind f = write()?;
        match stream::flush(f) { Ok(b) { give Err("open file"); } Err(e) {} }
        k <- k + 1;
    }
    bind g = async::group()?;
    match submit(g) { Ok(n) { give Err("unexpected success"); } Err(e) { show e; } }
    match async::finish(g) { Ok(n) { give Err("live group"); } Err(e) {} }
    give Ok(true);
}
task main() -> i64 {
    defer defer();
    unsafe {
        defer record_event(17);
        defer record_event(18);
        show last_event();
    }
    unsafe { show last_event(); }
    when true {
        bind e = Event(19);
        defer e.report();
    }
    vary n = 1;
    defer pair[text]("a" + "b", log(n));
    vary f = task() -> i64 { show "first"; give 0; };
    defer f();
    f <- task() -> i64 { show "second"; give 0; };
    cycle n < 6 {
        defer log(n);
        vary a = heap(2);
        a[0] <- n;
        n <- n + 1;
        when n == 2 { defer log(10); continue; }
        when n == 4 { break; }
        show a[0];
    }
    match early(true) { Ok(x) { defer log(6); show x; } Err(e) { give 1; } }
    match early(false) { Ok(x) { give 2; } Err(e) { show e; } }
    match resources() { Ok(b) { give 0; } Err(e) { show e; give 3; } }
}
"""
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "cleanup.larp"
    (work / "bridge.c").write_text("""
static long long last;
void record_event(long long n) { last = n; }
long long last_event(void) { return last; }
""")
    src.write_text(source)
    formatted = sp.check_output([driver, "fmt", src], cwd=work, timeout=30)
    src.write_bytes(formatted)
    assert sp.check_output([driver, "fmt", src], cwd=work, timeout=30) == formatted
    for opt in ("-O0", "-O3"):
        result = sp.run([driver, "run", src, opt, "--link", "bridge.c"], cwd=work, text=True, capture_output=True, timeout=90)
        expected = "0 17 19 1 10 1 2 2 3 7 8 9 7 6 9 failed failed first 1 end".split()
        assert (result.returncode, result.stdout.splitlines(), result.stderr) == (0, expected, ""), result
        assert (work / "log.bin").read_bytes() == b"done"
    for body, code in [
        ('defer len("abc");', 435),
        ('defer R(1);', 435),
        ('bind a = [1]; defer inspect(a[:]);', 436),
        ('vary n = 0; unsafe { defer save(&n); }', 436),
        ('later save_number(1);', 202),
    ]:
        src.write_text("""
record R { n: i64; }
task inspect(a: []i64) -> i64 { give len(a); }
task save(p: *i64) -> i64 { give 0; }
task save_number(n: i64) -> i64 { give n; }
task main() -> i64 { BODY give 0; }
""".replace("BODY", body))
        p = sp.run([driver, "check", src], cwd=work, text=True, capture_output=True, timeout=30)
        assert p.returncode == 1 and f"E{code}" in p.stderr, (body, p)
