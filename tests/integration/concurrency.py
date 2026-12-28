"""Run each process with a deadline so deadlocks cannot stall the suite."""
from pathlib import Path
import socket
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()


def build(path, opt):
    subprocess.run([larc, "build", path, opt], cwd=work, check=True, timeout=300)
    return work / (path.stem + (".exe" if sys.platform == "win32" else ""))


with tempfile.TemporaryDirectory(dir=".") as tmp:
    work = Path(tmp).resolve()
    # Four concurrent parents create and join more children than the registry
    # can hold at once. Each attempts to join a stale ID after slot reuse.
    burst = build(root / "benchmarks/spawn.larp", "-O3")
    total = subprocess.check_output([burst], input=b"80\n", cwd=work, timeout=30)
    assert int(total) == 4 * sum(range(80)), total
    for name, result in [("threads", b"42"), ("sync", b"4000"), ("network", b"255")]:
        for opt in ("-O0", "-O3"):
            exe = build(root / "examples" / (name + ".larp"), opt)
            for _ in range(5):
                p = subprocess.run([exe], cwd=work, capture_output=True, timeout=15)
                assert p.returncode == 0 and p.stdout.splitlines() == [result], (name, opt, p)

    # Independent TCP peer checks text encoding, byte boundaries and EOF.
    with socket.socket() as server:
        server.bind(("127.0.0.1", 0))
        server.listen()
        server.settimeout(10)
        src = work / "client.larp"
        src.write_text("""
use std.net;
task client() -> Result[i64, text] {
    match net::connect("127.0.0.1", 65536) {
        Ok(unexpected) { give Err("accepted invalid port"); }
        Err(reason) {}
    }
    bind s = net::connect("127.0.0.1", PORT)?;
    match net::send_byte(s, 256) {
        Ok(unexpected) { give Err("accepted invalid byte"); }
        Err(reason) {}
    }
    bind n = net::send(s, "LP🌍")?;
    bind sent = net::send_byte(s, 0)?;
    bind closed = net::close(s)?;
    give Ok(n);
}
task main() -> i64 {
    match client() {
        Ok(n) { show n; give 0; }
        Err(reason) { show reason; give 1; }
    }
}
""".replace("PORT", str(server.getsockname()[1])), encoding="utf8")
        exe = build(src, "-O2")
        p = subprocess.run([exe], cwd=work, capture_output=True, timeout=10)
        assert p.returncode == 0 and p.stdout.splitlines() == [b"6"], p
        conn, _ = server.accept()
        with conn:
            conn.settimeout(5)
            with conn.makefile("rb") as reader:
                assert reader.read(8) == "LP🌍\0".encode()
