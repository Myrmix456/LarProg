"""Verify request methods, framing and exact payloads over real loopback sockets."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import threading

larc = Path(sys.argv[1]).resolve()
root = Path(__file__).resolve().parents[2]
limit = 4 * 1024 * 1024

program = r'''
use std.http;
use std.aio;
use std.fs;

task upload(url: text) -> Result[i64, text] {
    bind first = http::post_json(url + "/json?mode=1#local", "{\"key\":\"Ж🌍\"}")?;
    show first.status;
    show first.body;
    bind second = http::put(url + "/empty", "", "text/plain")?;
    show second.status;
    bind third = http::patch(url + "/redirect", "a=123&b=4", "application/x-www-form-urlencoded")?;
    show third.status;
    bind fourth = http::delete(url + "/remove")?;
    show fourth.status;
    bind fifth = http::request("DELETE", url + "/delete", "a\nb", "text/plain; charset=utf-8")?;
    show fifth.status;
    bind block = fs::read_text("limit.dat")?;
    bind transfer = aio::put(url + "/limit", block, "text/plain")?;
    bind other = aio::post_json(url + "/async", "{\"async\":" + "true}")?;
    bind result = aio::await(other)?;
    show result.code;
    show result.data;
    bind large = aio::await(transfer)?;
    show large.code;
    match http::post(url, block + "x", "text/plain") {
        Ok(r) { give Err("accepted oversized body"); }
        Err(e) { show e; }
    }
    match http::post(url, "", "text/plain\r\nX-Injected: yes") {
        Ok(r) { give Err("accepted header injection"); }
        Err(e) { show e; }
    }
    match aio::patch(url, "data", "text/plain\nInvalid") {
        Ok(op) { give Err("accepted header injection"); }
        Err(e) { show e; }
    }
    match http::request("GET", url, "data", "text/plain") {
        Ok(r) { give Err("accepted GET body"); }
        Err(e) { show e; }
    }
    match aio::request("GET / HTTP/1.1", url, "x", "text/plain") {
        Ok(op) { give Err("accepted unknown method"); }
        Err(e) { show e; }
    }
    give Ok(0);
}
task main() -> i64 {
    match upload(input()) {
        Ok(n) { give n; }
        Err(e) { show e; give 1; }
    }
}
'''


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle_upload(self):
        length = int(self.headers.get("Content-Length", 0))
        data = self.rfile.read(length)
        self.server.requests.append((self.path, self.command, self.headers.get("Content-Type"), data))
        status = {"/empty": 204, "/remove": 404, "/redirect": 307}.get(self.path, 201)
        reply = b"" if status == 204 else "принято".encode()
        self.send_response(status)
        if status == 307:
            self.send_header("Location", "/unexpected")
        self.send_header("Content-Length", str(len(reply)))
        self.end_headers()
        self.wfile.write(reply)

    do_GET = do_POST = do_DELETE = do_PUT = do_PATCH = handle_upload


with tempfile.TemporaryDirectory(dir=".") as scratch, ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
    work = Path(scratch).resolve()
    src = work / "uploads.larp"
    src.write_text(program, encoding="utf8")
    (work / "limit.dat").write_bytes(b"x" * limit)
    base = f"http://127.0.0.1:{server.server_port}"
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for mode in ("c", "larprog"):
            server.requests = []
            p = sp.run([larc, "run", src, "--compiler=" + mode, "-O3"], cwd=work,
                       input=(base + "\n").encode(), capture_output=True, timeout=100)
            assert not p.returncode and not p.stderr, p
            assert p.stdout.decode().splitlines() == [
                "201", "принято", "204", "307", "404", "201", "201", "принято", "201",
                "HTTP body exceeds 4 MiB", "invalid HTTP content type", "aio: invalid HTTP content type",
                "invalid HTTP method or GET body", "aio: invalid HTTP method or GET body"
            ], p
            assert sorted(server.requests) == [
                ("/async", "POST", "application/json", b'{"async":true}'),
                ("/delete", "DELETE", "text/plain; charset=utf-8", b"a\nb"),
                ("/empty", "PUT", "text/plain", b""),
                ("/json?mode=1", "POST", "application/json", '{"key":"Ж🌍"}'.encode()),
                ("/limit", "PUT", "text/plain", b"x" * limit),
                ("/redirect", "PATCH", "application/x-www-form-urlencoded", b"a=123&b=4"),
                ("/remove", "DELETE", None, b"")
            ], [(path, method, mime, len(body)) for path, method, mime, body in server.requests]
            src2 = work / "bad.larp"
            src2.write_text('extern "C" task lp_http_request(url: text, status: *i64) -> text;')
            bad = sp.run([larc, "check", src2, "--lib", "--compiler=" + mode], cwd=work,
                         capture_output=True, timeout=30)
            assert bad.returncode == 1 and b"E382" in bad.stderr, bad
        out = sp.check_output([larc, "run", root / "examples/http_post.larp"], cwd=work,
                              input=(base + "/demo\n{}\n").encode(), timeout=90)
        assert out.decode().splitlines() == ["201", "принято"]
    finally:
        server.shutdown()
