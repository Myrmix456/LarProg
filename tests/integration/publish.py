"""Verify immutable publication, conditional updates and consumer builds."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import hashlib
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import threading

larc = Path(sys.argv[1]).resolve()
store = {}
writes = []


def tag(data):
    return '"' + hashlib.sha256(data).hexdigest() + '"'


class Registry(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path not in store:
            self.send_error(404)
            return
        data = store[self.path]
        self.send_response(200)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("ETag", tag(data))
        self.end_headers()
        self.wfile.write(data)

    def do_PUT(self):
        assert "Authorization" not in self.headers
        if self.path not in store:
            assert self.headers["If-None-Match"] == "*"
        elif self.headers.get("If-Match") != tag(store[self.path]):
            self.send_error(412)
            return
        data = self.rfile.read(int(self.headers["Content-Length"]))
        store[self.path] = data
        writes.append(self.path)
        self.send_response(201)
        self.end_headers()


def run(cwd, *args, error=False):
    p = sp.run([larc, *args], cwd=cwd, capture_output=True, timeout=90)
    assert bool(p.returncode) == error, p
    return p.stdout


with tempfile.TemporaryDirectory(dir=".") as scratch, ThreadingHTTPServer(("127.0.0.1", 0), Registry) as server:
    work = Path(scratch).resolve()
    lib = work / "answers"
    run(work, "new", "answers", "--lib")
    run(lib, "publish", "../repo", "--dry-run")
    assert not (work / "repo").exists()
    run(lib, "publish", "../repo")
    old = (work / "repo/answers/index.txt").read_bytes()
    run(lib, "publish", "../repo", error=True)
    assert (work / "repo/answers/index.txt").read_bytes() == old
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        base = f"http://127.0.0.1:{server.server_port}"
        run(lib, "publish", base)
        assert store["/answers/index.txt"] == old
        run(lib, "publish", base, error=True)
        manifest = lib / "Lar.toml"
        manifest.write_bytes(manifest.read_bytes().replace(b"0.1.0", b"0.1.1"))
        run(lib, "publish", base)
        assert writes[2::3] == ["/answers/index.txt"] * 2
        # Local and HTTP publication must agree on numeric identifier order.
        run(lib, "publish", "../repo")
        for label in ("rc.2", "rc.11", "beta-1"):
            manifest.write_text(f'[package]\nname = "answers"\nversion = "0.1.2-{label}"\n'
                                'kind = "lib"\n[dependencies]\n')
            run(lib, "publish", base)
            run(lib, "publish", "../repo")
        assert store["/answers/index.txt"] == (work / "repo/answers/index.txt").read_bytes()
        assert [row.split()[0] for row in store["/answers/index.txt"].splitlines()] == [
            b"0.1.2-rc.11", b"0.1.2-rc.2", b"0.1.2-beta-1", b"0.1.1", b"0.1.0"]
        before = store.copy()
        manifest.write_text(manifest.read_text().replace("beta-1", "rc.01"))
        run(lib, "publish", base, error=True)
        assert store == before
        run(work, "new", "consumer")
        app = work / "consumer"
        (app / "Lar.toml").write_text(f'[package]\nname = "app"\nversion = "1.0.0"\nkind = "bin"\n'
                                     f'registry = "{base}"\n[dependencies]\nanswers = "^0.1.0"\n')
        (app / "src/main.larp").write_text("use answers; task main() -> i64 { show answers::answer(); give 0; }")
        run(app, "check")
        assert "answers@0.1.1" in (app / "Lar.lock").read_text()
        run(app, "publish", base, error=True)
        # Publish a consumer library with a prerelease requirement. Its
        # transitive release must be pinned and usable offline by the app.
        run(work, "new", "bridge", "--lib")
        bridge = work / "bridge"
        (bridge / "Lar.toml").write_text(
            f'[package]\nname = "bridge"\nversion = "1.0.0-rc.1"\nkind = "lib"\n'
            f'registry = "{base}"\n[dependencies]\nanswers = ">=0.1.2-rc.2 <0.1.2"\n')
        (bridge / "src/lib.larp").write_text(
            "use answers; pub task answer() -> i64 { give answers::answer(); }")
        run(bridge, "publish", base)
        (app / "Lar.toml").write_text(
            f'[package]\nname = "app"\nversion = "1.0.0"\nkind = "bin"\n'
            f'registry = "{base}"\n[dependencies]\nbridge = "1.0.0-rc.1"\n')
        (app / "src/main.larp").write_text("use bridge; task main() -> i64 { show bridge::answer(); give 0; }")
        run(app, "update")
        assert "answers@0.1.2-rc.11|" in (app / "Lar.lock").read_text()
    finally:
        server.shutdown()
        thread.join()
    assert run(app, "run", "--locked", "--offline").strip() == b"42"
