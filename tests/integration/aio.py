"""Overlapping local HTTP requests, files, cancellation and TCP readiness."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import threading
import time

larc = Path(sys.argv[1]).resolve()

program = r'''
use std.aio;
use std.fs;
use std.net;
use std.thread;

task failure(op: aio::Operation) -> Result[bool, text] {
    match aio::await(op) {
        Ok(done) { give Err("expected failure"); }
        Err(msg) { show msg; }
    }
    match aio::poll(op) {
        Ok(ready) { give Err("failed operation still live"); }
        Err(msg) {}
    }
    give Ok(true);
}

task files(path: text) -> Result[bool, text] {
    bind write = aio::write_file(path, "π" + "x")?;
    bind done = aio::await(write)?;
    show done.code;
    bind append = aio::append_file(path, "🌍")?;
    bind saved = aio::await(append)?;
    show saved.code;
    bind op = aio::read_file(path)?;
    when !aio::wait(op, 5000)? { give Err("read timeout"); }
    when !aio::poll(op)? { give Err("poll consumed the result"); }
    bind result = aio::await(op)?;
    show result.data;
    show result.code;
    match aio::await(op) {
        Ok(again) { give Err("duplicate result"); }
        Err(msg) {}
    }
    bind a = failure(aio::read_file("missing")?)?;
    bind b = failure(aio::read_file("invalid")?)?;
    bind c = failure(aio::read_file("embedded-zero.dat")?)?;
    bind d = failure(aio::read_file("large")?)?;
    bind e = failure(aio::get("file:///bad")?)?;
    bind exact = aio::await(aio::read_file("limit")?)?;
    show exact.code;
    bind empty = aio::await(aio::read_file("empty")?)?;
    show empty.code;
    give Ok(true);
}

task batch(path: text) -> Result[i64, text] {
    vary ids = heap(1025);
    vary i = 0;
    cycle i < len(ids) {
        bind next = aio::read_file(path)?;
        ids[i] <- next.id;
        i <- i + 1;
    }
    vary sum = 0;
    cycle i > 0 {
        i <- i - 1;
        bind done = aio::await(aio::Operation(ids[i]))?;
        sum <- sum + done.code;
    }
    bind fresh = aio::read_file(path)?;
    match aio::cancel(aio::Operation(ids[0])) {
        Ok(value) { give Err("stale handle cancelled a new job"); }
        Err(msg) {}
    }
    bind final = aio::await(fresh)?;
    give Ok(sum + final.code);
}

task in_thread(id: i64) -> i64 {
    match aio::await(aio::Operation(id)) {
        Ok(done) { give done.code; }
        Err(msg) { give -10; }
    }
}

task sockets() -> Result[bool, text] {
    bind server = net::listen("127.0.0.1", 0)?;
    bind port = net::local_port(server)?;
    bind writer = net::connect("127.0.0.1", port)?;
    bind reader = net::accept(server)?;
    bind first = aio::receive(reader)?;
    when aio::poll(first)? { give Err("data before send"); }
    when aio::wait(first, 5)? { give Err("premature completion"); }
    match aio::wait(first, -2) {
        Ok(value) { give Err("invalid timeout accepted"); }
        Err(msg) {}
    }
    match aio::receive(reader) {
        Ok(duplicate) { give Err("concurrent TCP read"); }
        Err(msg) {}
    }
    match net::close(reader) {
        Ok(closed) { give Err("socket closed during read"); }
        Err(msg) {}
    }
    bind cancelled = aio::cancel(first)?;
    match aio::poll(first) {
        Ok(ready) { give Err("cancelled handle still live"); }
        Err(msg) {}
    }
    bind second = aio::receive(reader)?;
    bind sent = net::send_byte(writer, 255)?;
    when !aio::wait(second, 5000)? { give Err("receive timeout"); }
    when !aio::poll(second)? { give Err("lost byte"); }
    bind received = aio::await(second)?;
    show received.code;
    bind third = aio::receive(reader)?;
    bind worker = thread::spawn(in_thread, third.id)?;
    bind more = net::send_byte(writer, 0)?;
    show thread::join(worker)?;
    bind end = aio::receive(reader)?;
    bind wc = net::close(writer)?;
    bind eof = aio::await(end)?;
    show eof.code;
    bind rc = net::close(reader)?;
    give net::close(server);
}

task run() -> Result[i64, text] {
    bind url = input();
    bind file = "тест" + ".dat";
    when aio::workers() != 0 { give Err("eager start"); }
    vary n = 0;
    cycle n < 16 {
        bind empty = aio::await(aio::read_file("empty")?)?;
        when empty.code != 0 { give Err("unexpected file data"); }
        when aio::workers() != 1 { give Err("sequential reads grew pool"); }
        n <- n + 1;
    }
    bind a = aio::get(url + "/a")?;
    bind b = aio::get(url + "/b")?;
    bind first = aio::await(a)?;
    bind second = aio::await(b)?;
    show first.code;
    show first.data;
    show second.code;
    show second.data;
    when aio::workers() != 2 { give Err("two concurrent requests"); }
    // All four requests precede the write in the FIFO. None can complete
    // until this thread releases the server after cancelling the write.
    vary pending = heap(4);
    vary i = 0;
    cycle i < len(pending) {
        bind next = aio::get(url + "/full")?;
        pending[i] <- next.id;
        i <- i + 1;
    }
    when aio::workers() != 4 { give Err("pool failed to grow"); }
    bind queued = aio::write_file("cancelled.dat", "unexpected")?;
    bind removed = aio::cancel(queued)?;
    bind signal = fs::write("release.dat", "ok")?;
    cycle i > 0 {
        i <- i - 1;
        bind done = aio::await(aio::Operation(pending[i]))?;
        when done.code != 200 { give Err("concurrent HTTP fell short"); }
    }
    bind saved = files(file)?;
    show batch(file)?;
    bind held = aio::get(url + "/held")?;
    bind ack = aio::await(aio::get(url + "/ack")?)?;
    when ack.code != 200 { give Err("worker failed to start"); }
    when aio::wait(held, 1)? { give Err("request completed before release"); }
    bind dropped = aio::cancel(held)?;
    match aio::await(held) {
        Ok(done) { give Err("cancelled request returned data"); }
        Err(msg) {}
    }
    bind released = aio::await(aio::get(url + "/finish")?)?;
    when released.code != 200 { give Err("failed to unblock request"); }
    bind ok = sockets()?;
    bind last = aio::write_file("drained.dat", "done")?;
    give Ok(0);
}

task main() -> i64 {
    match run() {
        Ok(code) { give code; }
        Err(msg) { show msg; give 1; }
    }
}
'''


limited = r'''
use std.aio;
use std.async;
use std.fs;
use std.thread;

task fetch(id: i64) -> i64 {
    match aio::await(aio::Operation(id)) {
        Ok(done) { give done.code; }
        Err(msg) { give -1; }
    }
}

task read_back(n: i64) -> Result[i64, text] {
    bind path = "budget" + ".dat";
    bind data = path + "-region";
    bind write = aio::write_file(path, data)?;
    when n == 0 {
        when aio::poll(write)? { give Err("poll executed a write"); }
        when aio::wait(write, 2)? { give Err("timed wait executed a write"); }
    }
    bind saved = aio::await(write)?;
    bind read_op = aio::read_file(path)?;
    bind result = aio::await(read_op)?;
    when result.data != data { give Err("caller region was reset"); }
    when data != "budget.dat-region" { give Err("corrupt text"); }
    give Ok(aio::workers());
}

task worker(n: i64) -> i64 {
    match read_back(n) { Ok(k) { give k; } Err(reason) { show reason; give -1; } }
}

task test(url: text, expected: i64) -> Result[i64, text] {
    bind first = async::spawn(worker, expected)?;
    when async::await(first)? != expected { give Err("unexpected worker count"); }
    bind reply = aio::await(aio::get(url + "/single")?)?;
    when reply.data != "/single" { give Err("HTTP body"); }
    bind pending = aio::get(url + "/budget")?;
    bind thread_job = thread::spawn(fetch, pending.id)?;
    vary ready = false;
    cycle !ready {
        match fs::size("active.dat") { Ok(n) { ready <- n == 2; } Err(msg) {} }
    }
    bind blocked = aio::write_file("forbidden.dat", "bad")?;
    when aio::workers() != expected { give Err("worker limit exceeded"); }
    bind skipped = aio::cancel(blocked)?;
    bind dropped = aio::cancel(pending)?;
    bind release = fs::write("resume.dat", "ok")?;
    when thread::join(thread_job)? != -1 { give Err("cancelled result"); }
    bind last = aio::write_file("exit.dat", "saved")?;
    give Ok(expected);
}

task main() -> i64 {
    bind url = input();
    bind expected = read();
    match test(url, expected) {
        Ok(n) { show n; give 0; }
        Err(msg) { show msg; give 1; }
    }
}
'''


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/single":
            pass
        elif self.path == "/budget":
            self.server.marker.with_name("active.dat").write_bytes(b"ok")
            until = time.monotonic() + 8
            while not self.server.marker.with_name("resume.dat").exists():
                if time.monotonic() >= until:
                    self.send_error(503)
                    return
                time.sleep(0.01)
        elif self.path == "/held":
            self.server.active.set()
            self.server.release.wait(timeout=8)
        elif self.path == "/ack":
            if not self.server.active.wait(timeout=8):
                self.send_error(503)
                return
        elif self.path == "/finish":
            self.server.release.set()
        elif self.path == "/full":
            until = time.monotonic() + 8
            while not self.server.marker.exists():
                if time.monotonic() >= until:
                    self.send_error(503)
                    return
                time.sleep(0.01)
            try:
                self.server.full.wait(timeout=8)
            except threading.BrokenBarrierError:
                self.send_error(503)
                return
        else:
            # Neither response can complete until both requests are in flight.
            try:
                self.server.gate.wait(timeout=8)
            except threading.BrokenBarrierError:
                self.send_error(503)
                return
        body = self.path.encode()
        self.send_response(404 if self.path == "/b" else 200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


with tempfile.TemporaryDirectory(dir=".") as scratch, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as http:
    work = Path(scratch).resolve()
    src = work / "check_aio.larp"
    src.write_text(program, encoding="utf8")
    (work / "invalid").write_bytes(b"ok\xe2\x82")
    (work / "embedded-zero.dat").write_bytes(b"ok\0bad")
    (work / "large").write_bytes(b"x" * (4 * 1024 * 1024 + 1))
    (work / "limit").write_bytes(b"x" * (4 * 1024 * 1024))
    (work / "empty").write_bytes(b"")
    http.gate = threading.Barrier(2)
    http.full = threading.Barrier(4)
    http.marker = work / "release.dat"
    threading.Thread(target=http.serve_forever, daemon=True).start()
    try:
        defaults = dict(os.environ, LARPROG_IO_WORKERS="4", LARPROG_MAX_THREADS="8")
        for mode, opt in (("larprog", "-O0"), ("larprog", "-O3"), ("c", "-O3")):
            http.active = threading.Event()
            http.release = threading.Event()
            proc = sp.run([larc, "run", src, "--compiler=" + mode, opt], cwd=work,
                          input=f"http://127.0.0.1:{http.server_port}\n".encode(),
                          capture_output=True, timeout=100, env=defaults)
            assert not proc.returncode and not proc.stderr, proc
            assert proc.stdout.decode().splitlines() == [
                "200", "/a", "404", "/b", "3", "4", "πx🌍", "7",
                "aio: file or allocation failure", "aio: invalid UTF-8 or embedded NUL",
                "aio: invalid UTF-8 or embedded NUL", "aio: response exceeds 4 MiB",
                "aio: HTTP or TLS failure", "4194304", "0", "7182", "255", "0", "-1"
            ], proc
            assert (work / "тест.dat").read_bytes() == "πx🌍".encode()
            assert not (work / "cancelled.dat").exists()
            assert (work / "drained.dat").read_bytes() == b"done"
            (work / "drained.dat").unlink()
            http.marker.unlink()
        src.write_text(limited, encoding="utf8")
        for mode in ("larprog", "c"):
            sp.run([larc, "build", src, "--compiler=" + mode, "-O2"],
                   cwd=work, check=True, timeout=100, env=defaults)
            for total, io_limit, expected in ((1, 1, 0), (2, 4, 1), (8, 1, 1)):
                env = dict(defaults, LARPROG_MAX_THREADS=str(total),
                           LARPROG_IO_WORKERS=str(io_limit), LARPROG_WORKERS="1")
                proc = sp.run([src.with_suffix(larc.suffix)], cwd=work, env=env,
                              input=f"http://127.0.0.1:{http.server_port}\n{expected}\n",
                              text=True, capture_output=True, timeout=30)
                assert (proc.returncode, proc.stdout.strip(), proc.stderr) == (0, str(expected), ""), proc
                assert not (work / "forbidden.dat").exists()
                assert (work / "exit.dat").read_bytes() == b"saved"
                for file in ("exit.dat", "active.dat", "resume.dat"):
                    (work / file).unlink()
    finally:
        http.shutdown()

    example = Path(__file__).resolve().parents[2] / "examples/aio.larp"
    output = sp.check_output([larc, "run", example, "-O3"], cwd=work, timeout=100,
                             input=b"empty\nlimit\n")
    assert output.strip() == b"4194304", output
