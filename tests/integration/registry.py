"""Static and loopback registry resolution, backtracking and lock integrity."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import hashlib
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import threading

larc = Path(sys.argv[1]).resolve()
indexer = Path(__file__).resolve().parents[2] / "scripts/registry.py"


def run(*args, fail=None):
    p = sp.run([larc, *args], cwd=app, text=True, encoding="utf8",
               capture_output=True, timeout=90)
    if fail is None:
        assert not p.returncode and not p.stderr, (args, p)
    else:
        assert p.returncode == 1 and fail in p.stderr, (args, fail, p)
    assert not list(app.glob(".larc-*"))
    return p.stdout


def library(name, version, src, deps=""):
    path = repo / name / version
    (path / "src").mkdir(parents=True)
    (path / "src/lib.larp").write_bytes(src.encode())
    (path / "Lar.toml").write_bytes((
        f'[package]\nname = "{name}"\nversion = "{version}"\nkind = "lib"\n'
        f'[dependencies]\n{deps}\n').encode())
    return path


def refresh():
    for flags in ([], ["--check"]):
        sp.run([sys.executable, indexer, repo, *flags], check=True, timeout=30)


def project(base, deps):
    manifest.write_bytes((
        '[package]\nname = "app"\nversion = "0.1.0"\nkind = "bin"\n'
        f'registry = "{base}"\n[dependencies]\n{deps}\n').encode())


class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        requests.append(self.path)
        super().do_GET()


with tempfile.TemporaryDirectory(prefix="lar registry ", dir=".") as scratch:
    work = Path(scratch).resolve()
    app, repo = work / "app", work / "registry"
    (app / "src").mkdir(parents=True)
    manifest, lock = app / "Lar.toml", app / "Lar.lock"
    source = app / "src/main.larp"
    source.write_text("use a; use b; task main() -> i64 { show a::n() + b::n(); give 0; }")
    for v, n in [("1.9.9", 8), ("1.10.0", 10), ("2.0.0", 99)]:
        library("shared", v, "pub task n() -> i64 { give %d; }" % n)
    module = "use shared; pub task n() -> i64 { give shared::n(); }"
    library("a", "1.1.0", module, 'shared = "^2.0.0"')
    library("a", "1.0.0", module, 'shared = "^1.0.0"')
    library("b", "1.0.0", module, 'shared = ">=1.9.0 <2.0.0"')
    for v in ("0.0.3", "0.0.4", "0.1.0", "0.1.9", "0.2.0", "1.0.0"):
        library("other-lib", v, "pub task value() -> i64 { give 1; }")
    library("loop", "1.0.0", module, 'loop = "*"')
    library("fallback", "1.1.0", module, 'fallback = "*"')
    library("fallback", "1.0.0", "pub task n() -> i64 { give 0; }")
    library("escape", "1.0.0", module, 'foo = "../../outside"')
    refresh()
    project("../registry", 'b = "~1.0.0"\na = "^1.0.0"')
    run("lock")
    initial = lock.read_bytes()
    assert b"shared@1.10.0" in initial and b"a@1.0.0" in initial and b"a@1.1.0" not in initial
    assert str(work).encode() not in initial
    assert run("run", "--locked", "--offline") == "20\n"
    project("../registry", 'a = "^1.0.0"\nb = "~1.0.0"')
    run("check", "--locked")
    assert lock.read_bytes() == initial
    # A compatible release is picked only on explicit update.
    newest = library("shared", "1.12.0", "pub task n() -> i64 { give 21; }")
    refresh()
    run("check")
    assert lock.read_bytes() == initial
    run("update")
    pinned = lock.read_bytes()
    assert b"shared@1.12.0" in pinned
    assert run("run", "--locked") == "42\n"
    project("../registry", 'a = "^1.0.0"\nb = "~1.0.0"\nshared = "=2.0.0"')
    run("lock", fail="version conflict")
    assert lock.read_bytes() == pinned
    project("../registry", 'a = "^1.0.0"\nb = "~1.0.0"')
    saved = manifest.read_bytes()
    run("add", "escape@*", fail="cannot depend on local paths")
    run("add", "loop@*", fail="cycle")
    run("add", "bad", "other-lib@^01.0.0", fail="invalid version")
    assert manifest.read_bytes() == saved and lock.read_bytes() == pinned
    run("add", "fallback@^1.0.0")
    assert b"fallback@1.0.0" in lock.read_bytes()
    run("add", "small", "other-lib@^0.1.0")
    assert b"other-lib@0.1.9" in lock.read_bytes()
    project("../registry", 'small = "other-lib@^0.0.3"')
    run("lock")
    assert b"other-lib@0.0.3" in lock.read_bytes()
    project("../registry", 'small = "other-lib@~0.1.0"')
    run("lock")
    assert b"other-lib@0.1.9" in lock.read_bytes()
    project("../registry", 'small = "other-lib@=0.1.0"')
    run("check", "--locked", fail="stale")
    run("lock")
    assert b"other-lib@0.1.0" in lock.read_bytes()
    # Do not silently accept new bytes for an already pinned release.
    project("../registry", 'shared = "^1.0.0"')
    run("lock")
    saved = lock.read_bytes()
    file = newest / "src/lib.larp"
    contents = file.read_bytes()
    key = hashlib.sha256(contents).hexdigest()
    assert key.encode() in saved
    cache = app / ".lar-cache" / key
    cache.write_bytes(b"bad")
    run("lock", fail="SHA-256 mismatch")
    cache.unlink()
    file.write_bytes(b"bad")
    run("lock", fail="SHA-256 mismatch")
    refresh()
    run("update", fail="changed a pinned source")
    assert lock.read_bytes() == saved
    file.write_bytes(contents)
    refresh()
    # Resolve from a cold cache. The transport is local and deterministic.
    (app / ".lar-cache").rename(work / "saved-cache")
    requests = []
    handler = partial(Handler, directory=str(repo))
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            project(f"http://127.0.0.1:{server.server_port}", 'a = "^1.0.0"')
            run("check", "--offline", fail="offline")
            assert requests == []
            run("add", "b@^1.0.0")
            assert "/shared/index.txt" in requests
            # b already excludes 2.x while trying a@1.1.0. Backtrack
            # before requesting that impossible release's manifest.
            assert "/shared/2.0.0/Lar.toml" not in requests, requests
            assert "/shared/1.12.0/src/lib.larp" in requests
            assert not any(p.endswith("/src/lib.larp") and "/1.1.0/" in p for p in requests)
            requests.clear()
            cache.unlink()
            run("check", "--locked", "--offline", fail="offline")
            assert requests == []
            run("check", "--locked")
            assert requests == ["/shared/1.12.0/src/lib.larp"], requests
        finally:
            server.shutdown()
    assert run("run", "--offline", "--locked") == "42\n"
    previous = lock.read_bytes()
    project("../registry",
            'first = "shared@^1.0.0"\nsecond = "shared@^2.0.0"')
    run("lock", fail="required by app as second")
    run("check", "--offline", fail="required by app as second")
    assert lock.read_bytes() == previous
    project("http://example.invalid", 'shared = "*"')
    run("lock", fail="requires HTTPS")
    project("../registry", 'shared = "*"')
    run("check", "--locked", fail="registry changed")

    # Check the Python indexer's order independently of the self-hosted
    # resolver. Feed larc an ascending index to force its own comparisons.
    labels = ["0.0.3-rc.1", "0.0.3", "1.0.0-0", "1.0.0-9", "1.0.0-10",
              "1.0.0-123456789012345678901234567890", "1.0.0-Alpha-X",
              "1.0.0-alpha", "1.0.0-alpha.1", "1.0.0-alpha.beta",
              "1.0.0-beta", "1.0.0-beta.2", "1.0.0-beta.11", "1.0.0-rc.1",
              "1.0.0", "1.1.0-rc.1"]
    for version in labels:
        library("preview", version, "pub task n() -> i64 { give 42; }")
    refresh()
    index = repo / "preview/index.txt"
    rows = index.read_text().splitlines()
    assert [row.split()[0] for row in rows] == labels[::-1]
    index.write_bytes(("\n".join(rows[::-1]) + "\n").encode())
    for older, newer in zip(labels[2:14], labels[3:15]):
        project("../registry", f'preview = ">=1.0.0-0 <{newer}"')
        run("update")
        assert f"preview@{older}|" in lock.read_text(), (older, newer, lock.read_text())
    for spec, expected in [("*", "1.0.0"), ("^1.0.0", "1.0.0"),
                           ("^1.0.0-beta", "1.0.0"), ("^0.0.3-rc.1", "0.0.3"),
                           ("~1.0.0-alpha <1.0.0", "1.0.0-rc.1"),
                           ("1.1.0-rc.1", "1.1.0-rc.1")]:
        project("../registry", f'preview = "{spec}"')
        run("update")
        assert f"preview@{expected}|" in lock.read_text(), spec
    source.write_text("use preview; task main() -> i64 { show preview::n(); give 0; }")
    assert run("run", "--locked", "--offline") == "42\n"
    pinned = lock.read_bytes()
    project("../registry", 'preview = "*"')
    run("check", "--locked", fail="stale")
    project("../registry", 'one = "preview@1.1.0-rc.1"\ntwo = "preview@*"')
    run("lock", fail="version conflict")
    for suffix in ("", "01", ".a", "x..y", "x.", "a_b", "α", "rc+build", "a" * 250):
        project("../registry", f'preview = "1.0.0-{suffix}"')
        run("lock", fail="invalid version")
    assert lock.read_bytes() == pinned
