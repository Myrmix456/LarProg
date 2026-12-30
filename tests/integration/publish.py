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
        run(work, "new", "consumer")
        app = work / "consumer"
        (app / "Lar.toml").write_text(f'[package]\nname = "app"\nversion = "1.0.0"\nkind = "bin"\n'
                                     f'registry = "{base}"\n[dependencies]\nanswers = "^0.1.0"\n')
        (app / "src/main.larp").write_text("use answers; task main() -> i64 { show answers::answer(); give 0; }")
        run(app, "check")
        assert "answers@0.1.1" in (app / "Lar.lock").read_text()
        run(app, "publish", base, error=True)
    finally:
        server.shutdown()
        thread.join()
    assert run(app, "run", "--locked", "--offline").strip() == b"42"
