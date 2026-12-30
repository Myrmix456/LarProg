"""Exercise the installed driver, including paths, locks and invocation cleanup."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()


def run(folder, *args, status=0, stdin=""):
    p = sp.run([larc, *args], cwd=folder, input=stdin, encoding="utf8",
               capture_output=True, timeout=120)
    assert p.returncode == status, (args, p.returncode, p.stdout, p.stderr)
    assert not list(folder.glob(".larc-*")), list(folder.glob(".larc-*"))
    return p


with tempfile.TemporaryDirectory(prefix="lar packages ", dir=".") as scratch:
    root = Path(scratch).resolve()
    app, lib, shared = root / "tiny-app", root / "lib", root / "shared"
    run(root, "new", app.name)
    run(root, "new", lib.name, "--lib")
    run(root, "new", shared.name, "--lib")
    run(root, "new", app.name, status=1)
    run(root, "new", "bad name", status=1)
    run(app, "check", ".", "--locked")
    assert run(app, "run", "--locked").stdout == "Hello, tiny-app!\n"
    run(lib, "check")
    run(lib, "add", "base", "../shared")
    (lib / "src/lib.larp").write_text(
        "use base; pub task value() -> i64 { give base::answer() + 1; }", encoding="utf8")
    run(app, "add", "helper", "../lib")
    run(app, "add", "base", "../shared")
    (app / "local file.larp").write_text(
        "pub task inc() -> i64 { give 3; }", encoding="utf8")
    run(app, "add", "local", "./local file.larp")
    source = app / "src/main.larp"
    source.write_text("""
use std.os;
use helper;
use local;
task main() -> i64 {
    show helper::value() + local::inc();
    when os::arg_count() > 0 {
        match os::arg(0) { Ok(a) { show a; } Err(msg) { give 1; } }
    }
    give 0;
}
""", encoding="utf8")
    manifest, lock = app / "Lar.toml", app / "Lar.lock"
    snapshot = manifest.read_bytes(), lock.read_bytes()
    assert snapshot[1].count(b"base = ") == 1
    assert snapshot[1].index(b"base = ") < snapshot[1].index(b"helper = ")
    assert str(root).encode() not in snapshot[1]
    run(app, "lock")
    assert lock.read_bytes() == snapshot[1]
    run(app, "build", "--locked", "-O2")
    exe = app / (app.name + larc.suffix)
    assert sp.check_output([exe], cwd=app, text=True, timeout=10) == "46\n"
    assert run(app, "run", ".", "--locked", "--", "--locked").stdout == "46\n--locked\n"
    for key, path in [("base", "../lib"), ("bad!", "../shared"), ("ghost", "../missing"),
                      ("abs", "/tmp/bad"), ("std", "../shared"), ("binary", ".")]:
        run(app, "add", key, path, status=1)
        assert snapshot == (manifest.read_bytes(), lock.read_bytes())
    # Cycle in manifests, regardless of the use graph. No partial lock updates.
    run(shared, "add", "back", "../lib", status=1)
    (shared / "src/lib.larp").write_text(
        "pub task answer() -> i64 { give 7; }", encoding="utf8")
    assert "stale" in run(app, "check", "--locked", status=1).stderr
    assert snapshot[1] == lock.read_bytes()
    run(app, "lock")
    assert snapshot[1] != lock.read_bytes()
    assert run(app, "run", "--locked").stdout == "11\n"
    missing = app / "saved.lock"
    lock.rename(missing)
    assert "missing" in run(app, "check", "--locked", status=1).stderr
    assert not lock.exists()
    run(app, "check")
    assert lock.read_bytes() == missing.read_bytes()
    source.write_text("task main() -> i64 { give false; }", encoding="utf8")
    assert "E301" in run(app, "check", status=1).stderr
    # A failed cell must not poison later declarations.
    session = run(root, "repl", stdin="bind x = 7;\nx * 6\nbind broken = ;\nx + 1\n"
                  ":reset\nbind x = 99;\nx\n:quit\n")
    assert session.stdout.splitlines() == ["42", "8", "99"], session
    assert session.stderr
