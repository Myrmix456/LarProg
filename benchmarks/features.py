"""Checked end-to-end workloads for the application libraries and compiler."""
import argparse
import hashlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import statistics
import subprocess as sp
import sys
import tempfile
import threading
import time

GROWTH = """
use std.dynamic;
use std.vec;
use std.maps;
use std.strings;

task exercise(n: i64) -> Result[i64, text] {
    vary xs = heap[vec::Vec[i64]](1);
    vary map = heap[maps::HashMap[i64]](1, maps::empty[i64](0));
    vary set = heap[maps::HashSet](1, maps::empty_set());
    vary i = 0;
    cycle i < n {
        bind key = strings::integer(i);
        bind a = dynamic::push[i64](grow(xs), i)?;
        bind b = dynamic::put[i64](grow(map), key, i)?;
        bind c = dynamic::add(grow(set), key)?;
        i <- i + 1;
    }
    vary sum = 0;
    cycle i > 0 {
        i <- i - 1;
        bind key = strings::integer(i);
        when !maps::contains(set[:], key) { give Err("missing key"); }
        sum <- sum + maps::get[i64](map[:], key)? + vec::get[i64](xs[:], i)?;
    }
    give Ok(sum);
}
task main() -> i64 {
    match exercise(read()) {
        Ok(value) { show value; give 0; }
        Err(msg) { show msg; give 1; }
    }
}
"""


CLOSURES = """
task accumulator(step: i64) -> Closure {
    vary state = 0;
    give task(x: i64) -> i64 {
        state <- state + step + x;
        give state;
    };
}
task main() -> i64 {
    bind n = read();
    bind next = accumulator(3);
    vary i = 0;
    vary checksum = 0;
    cycle i < n {
        checksum <- checksum + next(i % 7);
        i <- i + 1;
    }
    show checksum;
    give 0;
}
"""


ASYNC_IO = """
use std.aio;

task batch() -> Result[i64, text] {
    vary ids = heap(32);
    vary i = 0;
    cycle i < 32 {
        bind next = aio::read_file("block.txt")?;
        ids[i] <- next.id;
        i <- i + 1;
    }
    vary checksum = 0;
    cycle i > 0 {
        i <- i - 1;
        bind done = aio::await(aio::Operation(ids[i]))?;
        when done.code != bytes(done.data) { give Err("incorrect byte count"); }
        checksum <- checksum + done.code + len(done.data);
    }
    give Ok(checksum);
}
task run(n: i64) -> Result[i64, text] {
    vary count = 0;
    vary checksum = 0;
    cycle count < n {
        checksum <- checksum + batch()?;
        count <- count + 1;
    }
    give Ok(checksum);
}
task main() -> i64 {
    match run(read()) {
        Ok(value) { show value; give 0; }
        Err(msg) { show msg; give 1; }
    }
}
"""


CONTROL = """
task main() -> i64 {
    bind n = read();
    vary i = 0;
    vary total = 0;
    cycle true {
        i <- i + 1;
        when i > n { break; }
        when i % 3 == 0 { continue; }
        total <- total + i;
    }
    show total;
    give 0;
}
"""


UPLOAD = """
use std.http;
use std.fs;

task send(url: text) -> Result[i64, text] {
    bind block = fs::read_text("block.txt")?;
    vary total = 0;
    vary i = 0;
    cycle i < 32 {
        bind result = http::post(url, block, "text/plain; charset=utf-8")?;
        when result.status != 200 { give Err("server error"); }
        when result.body != block { give Err("changed payload"); }
        total <- total + bytes(result.body);
        i <- i + 1;
    }
    give Ok(total);
}
task main() -> i64 {
    match send(input()) {
        Ok(n) { show n; give 0; }
        Err(msg) { show msg; give 1; }
    }
}
"""


class Echo(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        data = self.rfile.read(int(self.headers["Content-Length"]))
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


def measure(driver, work, name, source, data, expected, count):
    src = work / (name + ".larp")
    src.write_text(source, encoding="utf-8")
    sp.run([driver, "build", src, "-O3"], cwd=work, check=True, timeout=180)
    exe = src.with_suffix(".exe" if sys.platform == "win32" else "")
    samples = []
    for _ in range(count + 1):
        start = time.perf_counter_ns()
        value = sp.check_output([exe], cwd=work, input=data, text=True, timeout=90)
        samples.append((time.perf_counter_ns() - start) / 1e6)
        if value.strip() != str(expected):
            raise ValueError(f"{name} returned {value!r}, expected {expected}")
    samples = samples[1:]
    median = statistics.median(samples)
    mad = statistics.median(abs(x - median) for x in samples)
    print(f"| {name} | {count} | {median:.3f} | {mad:.3f} | {expected} |")


def registry(driver, work, count):
    """Resolve a chain with 24 libraries and 3 candidates per package."""
    root = work / "packages"
    root.mkdir()
    (root / "Lar.toml").write_text(
        '[package]\nname = "app"\nversion = "1.0.0"\nkind = "bin"\n'
        'registry = "repo"\n[dependencies]\nlib0 = "^1.0.0"\n', encoding="utf8")
    for i in range(24):
        dep = f'lib{i+1} = "^1.0.0"\n' if i < 23 else ""
        folder = root / "repo" / f"lib{i}"
        rows = []
        for version in ("1.1.0", "2.0.0", "1.10.0"):
            directory = folder / version
            (directory / "src").mkdir(parents=True)
            manifest = (f'[package]\nname = "lib{i}"\nversion = "{version}"\nkind = "lib"\n'
                        f'[dependencies]\n{dep}').encode()
            source = f"pub task n() -> i64 {{ give {i}; }}".encode()
            (directory / "Lar.toml").write_bytes(manifest)
            (directory / "src/lib.larp").write_bytes(source)
            rows.append(f"{version} {hashlib.sha256(manifest).hexdigest()} {hashlib.sha256(source).hexdigest()}\n")
        (folder / "index.txt").write_bytes("".join(rows).encode())
    samples = []
    for _ in range(count + 1):
        start = time.perf_counter_ns()
        sp.run([driver, "update"], cwd=root, check=True, timeout=90)
        samples.append((time.perf_counter_ns() - start) / 1e6)
        if (root / "Lar.lock").read_bytes().count(b"@1.10.0|") != 24:
            raise ValueError("unexpected registry selection")
    median = statistics.median(samples[1:])
    mad = statistics.median(abs(x - median) for x in samples[1:])
    print(f"| registry | {count} | {median:.3f} | {mad:.3f} | 24 |")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("--runs", type=int, default=7)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    driver = args.driver.resolve()
    print("| Workload | Runs | Median (ms) | MAD (ms) | Checksum |")
    print("|---|---:|---:|---:|---:|")
    with tempfile.TemporaryDirectory(dir=".") as scratch:
        work = Path(scratch).resolve()
        n = 50000
        measure(driver, work, "growth", GROWTH, f"{n}\n", n * (n - 1), args.runs)
        n = 7000000
        # Each step contributes to the current sum and every subsequent sum.
        expected = sum((3 + k) * ((n - k) * (n // 7) - 7 * (n // 7) * (n // 7 - 1) // 2)
                       for k in range(7))
        measure(driver, work, "closures", CLOSURES, f"{n}\n", expected, args.runs)
        n = 64
        block = "LP\u03c0" * 1024
        (work / "block.txt").write_bytes(block.encode())
        expected = n * 32 * (len(block) + len(block.encode()))
        measure(driver, work, "async_io", ASYNC_IO, f"{n}\n", expected, args.runs)
        with HTTPServer(("127.0.0.1", 0), Echo) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            try:
                url = f"http://127.0.0.1:{server.server_port}/echo\n"
                measure(driver, work, "upload", UPLOAD, url, 32 * len(block.encode()), args.runs)
            finally:
                server.shutdown()
        registry(driver, work, args.runs)
        n = 6000000
        d = n // 3
        expected = n * (n + 1) // 2 - 3 * d * (d + 1) // 2
        measure(driver, work, "control", CONTROL, f"{n}\n", expected, args.runs)


if __name__ == "__main__":
    main()
