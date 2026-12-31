"""Loopback HTTP, TLS rejection, DNS and datagrams. No public network needed."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import socket
import ssl
import subprocess as sp
import sys
import tempfile
import threading

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()


def build(source):
    sp.run([larc, "build", source, "-O2"], cwd=work, check=True, timeout=120)
    return work / (source.stem + (".exe" if os.name == "nt" else ""))


def run(exe, data, status=0):
    p = sp.run([exe], cwd=work, input=data.encode(), capture_output=True, timeout=25)
    assert p.returncode == status and not p.stderr, (p, data[:256])
    return p.stdout.decode("utf8").replace("\r\n", "\n")


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def handle(self):
        try:
            super().handle()
        except (BrokenPipeError, ConnectionResetError):
            # Schannel may finish TLS before rejecting the certificate.
            pass

    def do_GET(self):
        status, body = {
            "/": (200, b"ok"),
            "/path?q=1": (200, "LarProg Ж🌍".encode()),
            "/samples": (200, '{"site":"Luna π","readings":[2,-1,8]}'.encode()),
            "/empty": (204, b""),
            "/move": (302, b"moved"),
            "/not-modified": (304, b""),
            "/truncated": (200, b"ab"),
            "/invalid": (200, b"\xe2\x82"),
            "/nul": (200, b"a\0b"),
        }.get(self.path, (404, b"missing"))
        if self.path == "/large":
            status, body = 200, b"x" * (4 * 1024 * 1024 + 1)
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/")
        length = 10 if self.path in ("/truncated", "/not-modified") else len(body)
        self.send_header("Content-Length", str(length))
        self.end_headers()
        self.wfile.write(body)


def reject_self_signed(client):
    # Git for Windows includes OpenSSL even when it isn't on PATH.
    openssl = shutil.which("openssl")
    if not openssl:
        candidate = Path(os.environ.get("ProgramW6432", "C:/Program Files")) / "Git/usr/bin/openssl.exe"
        if not candidate.is_file():
            print("LP-COVERAGE tls-self-signed skipped-no-openssl")
            return
        openssl = str(candidate)
    sp.run([openssl, "req", "-x509", "-nodes", "-newkey", "rsa:2048",
            "-keyout", "key.pem", "-out", "crt.pem", "-days", "1",
            "-subj", "/CN=localhost", "-addext", "subjectAltName=IP:127.0.0.1"],
           cwd=work, check=True, capture_output=True, timeout=30)
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    context.load_cert_chain(work / "crt.pem", work / "key.pem")
    connected = threading.Event()
    context.set_servername_callback(lambda *args: connected.set())
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        server.socket = context.wrap_socket(server.socket, server_side=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            assert run(client, f"https://127.0.0.1:{server.server_port}/\n", 1) == (
                "HTTP transport or TLS failure\n")
            assert connected.is_set(), "expected an actual TLS handshake"
            print("LP-COVERAGE tls-self-signed passed")
        finally:
            server.shutdown()


with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    client = build(root / "examples/http_get.larp")
    for bad in ("file:///etc/hosts", "http://", "ftp://localhost", "https://user@localhost/",
                "http://:80/", "http://127.0.0.1:65536/", "http://localhost:abc/",
                "http://::1/", "http://[::1]:/"):
        assert run(client, bad + "\n", 1) == "invalid HTTP URL\n"
    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}"
        try:
            assert run(client, base + "\n") == "200\nok\n"
            assert run(client, base + "/path?q=1#fragment\n") == "200\nLarProg Ж🌍\n"
            assert run(client, base + "/empty\n") == "204\n\n"
            assert run(client, base + "/move\n") == "302\nmoved\n"
            assert run(client, base + "/not-modified\n") == "304\n\n"
            assert run(client, base + "/truncated\n", 1) == "HTTP transport or TLS failure\n"
            assert run(client, base + "/404\n") == "404\nmissing\n"
            for path in ("/nul", "/invalid"):
                assert run(client, base + path + "\n", 1) == "HTTP body is not UTF-8 text\n"
            assert run(client, base + "/large\n", 1) == "HTTP body exceeds 4 MiB\n"
            app = work / "readings"
            shutil.copytree(root / "docs/samples/readings", app)
            for step in (["lock"], ["build", "--locked", "-O2"]):
                sp.run([larc, *step], cwd=app, check=True, timeout=120)
            exe = app / ("readings" + (".exe" if os.name == "nt" else ""))
            assert run(exe, base + "/samples\n") == "Mean at Luna π\n3\n"
            assert run(exe, base + "/404\n", 1) == "HTTP 404\n"
        finally:
            server.shutdown()
    reject_self_signed(client)

    assert run(build(root / "examples/udp.larp"), "") == "Hello over UDP\n"
    sample = work / "datagrams.larp"
    sample.write_text("""
use std.net;
task check(ip: text) -> Result[i64, text] {
    bind local = net::resolve("localhost", 4)?;
    when local.family != 4 { give Err("resolver ignored requested family"); }
    bind addr = net::resolve(ip, 0)?;
    bind listener = net::listen(ip, 0)?;
    bind port = net::local_port(listener)?;
    bind client = net::connect(ip, port)?;
    bind server = net::accept(listener)?;
    bind sent = net::send(client, "L")?;
    match net::receive(server)? {
        Data(value) { show value; }
        End { give Err("unexpected EOF"); }
    }
    bind c1 = net::close(client)?;
    bind c2 = net::close(server)?;
    bind c3 = net::close(listener)?;
    bind sender = net::udp_bind(ip, 0)?;
    bind receiver = net::udp_bind(ip, 0)?;
    bind target = net::local_port(receiver)?;
    bind empty = net::udp_send(sender, ip, target, "")?;
    bind hello = net::udp_send(sender, ip, target, "Ж")?;
    show net::udp_receive(receiver)?;
    show net::udp_receive(receiver)?;
    match net::send(sender, "test") {
        Ok(x) { give Err("wrong socket type"); }
        Err(msg) {}
    }
    bind c4 = net::close(sender)?;
    bind c5 = net::close(receiver)?;
    match net::udp_send(sender, ip, target, "test") {
        Ok(x) { give Err("stale handle"); }
        Err(msg) {}
    }
    give Ok(addr.family);
}
task main() -> i64 {
    match check(input()) {
        Ok(family) { show family; give 0; }
        Err(reason) { show reason; give 1; }
    }
}
""", encoding="utf8")
    udp = build(sample)
    assert run(udp, "127.0.0.1\n") == "76\n\nЖ\n4\n"
    try:
        with socket.socket(socket.AF_INET6) as probe:
            probe.bind(("::1", 0))
    except OSError:
        print("LP-COVERAGE ipv6-loopback skipped-no-loopback")
    else:
        print("LP-COVERAGE ipv6-loopback passed")
        assert run(udp, "::1\n") == "76\n\nЖ\n6\n"
