"""Check UTF-8 streaming, raw bytes and invalidated handles."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()

program = r'''
use std.stream;

task run() -> Result[i64, text] {
    bind path = input();
    match stream::open(path, "rw") {
        Ok(f) { give Err("accepted invalid mode"); }
        Err(msg) {}
    }
    bind first = stream::open(path, "w")?;
    show stream::write(first, "π\n")?;
    bind flushed = stream::flush(first)?;
    match stream::read_line(first) {
        Ok(line) { give Err("read from writer"); }
        Err(msg) {}
    }
    bind closed = stream::close(first)?;
    bind second = stream::open(path, "a")?;
    match stream::write(first, "invalid") {
        Ok(n) { give Err("stale handle worked"); }
        Err(msg) {}
    }
    match stream::close(first) {
        Ok(ok) { give Err("double close"); }
        Err(msg) {}
    }
    bind zero = stream::write_byte(second, 0)?;
    bind high = stream::write_byte(second, 255)?;
    match stream::write_byte(second, 256) {
        Ok(done) { give Err("invalid byte"); }
        Err(msg) {}
    }
    bind stopped = stream::close(second)?;
    bind file = stream::open(path, "r")?;
    match stream::write(file, "oops") {
        Ok(n) { give Err("wrote to reader"); }
        Err(msg) {}
    }
    bind line = stream::read_line(file)?;
    show line.value;
    show stream::read_byte(file)?;
    show stream::read_byte(file)?;
    show stream::read_byte(file)?;
    bind done = stream::close(file)?;

    bind source = stream::open("bad.dat", "r")?;
    vary i = 0;
    cycle i < 3 {
        match stream::read_line(source) {
            Ok(value) { give Err("accepted invalid line"); }
            Err(message) { show message; }
        }
        i <- i + 1;
    }
    bind last = stream::read_line(source)?;
    show last.value;
    bind end = stream::read_line(source)?;
    when !end.eof { give Err("expected EOF"); }
    bind ok = stream::close(source)?;
    give Ok(0);
}

task main() -> i64 {
    match run() {
        Ok(n) { give n; }
        Err(msg) { show msg; give 1; }
    }
}
'''

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "check_stream.larp"
    src.write_text(program, encoding="utf8")
    (work / "bad.dat").write_bytes(b"a\xffb\nzero\0byte\n" + b"x" * (2**20 + 1) + b"\nvalid")
    filename = "sample тест.dat"
    example = root / "examples/stream.larp"
    for mode in ("c", "larprog"):
        def run(path):
            p = sp.run([larc, "run", path, f"--compiler={mode}", "-O3"], cwd=work,
                       input=(filename + "\n").encode(), capture_output=True, timeout=120)
            assert p.returncode == 0, (mode, path, p.stdout, p.stderr)
            return p.stdout.decode("utf8").splitlines()

        assert run(src) == ["3", "π", "0", "255", "-1",
                            "stream: invalid UTF-8 or NUL", "stream: invalid UTF-8 or NUL",
                            "stream: line exceeds 1 MiB", "valid"]
        assert (work / filename).read_bytes() == "π\n".encode() + b"\0\xff"
        (work / filename).write_bytes("π\r\n\n🌙\nlast".encode())
        assert run(example) == ["π", "", "🌙", "last", "4"]
        (work / filename).write_bytes(b"")
        assert run(example) == ["0"]
