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

with tempfile.TemporaryDirectory(prefix="lar workspace ", dir=".") as scratch:
    root = Path(scratch).resolve()
    members = root / "my packages 例"
    members.mkdir()
    lib, app, suite = (members / name for name in ("shared", "client", "suite"))
    run(members, "new", lib.name, "--lib")
    for path in (app, suite):
        run(members, "new", path.name)
        run(path, "add", "base", "../shared")
        (path / "src/main.larp").write_text("""
use base;
task main() -> i64 { show base::answer(); give 0; }
""")
    manifest = root / "Lar.workspace"
    packages = "package my packages 例/shared\npackage my packages 例/client\n"
    listing = "# explicit test entry\n\ntest my packages 例/suite\n" + packages
    for invalid, problem in [
        ("# empty", "empty"),
        ("package ../outside", "invalid"),
        ("package my packages 例/../my packages 例/client", "invalid"),
        ("test my packages 例/shared", "binary"),
        ("package my packages 例/client\n" + packages, "duplicate"),
        ("unknown x", "expected"),
    ]:
        manifest.write_text(invalid, encoding="utf8")
        assert problem in run(root, "workspace", "check", status=1).stderr
    if sys.platform != "win32":
        (root / "alias").symlink_to(members, target_is_directory=True)
        manifest.write_text("package alias/shared")
        assert "invalid" in run(root, "workspace", "check", status=1).stderr
    manifest.write_text(packages, encoding="utf8")
    assert "no test packages" in run(root, "workspace", "test", status=1).stderr
    manifest.write_bytes(listing.replace("\n", "\r\n").encode())
    run(root, "workspace", "check", "--locked", "--offline")
    run(root, "workspace", "build", "-O2")
    binary = app / ("client" + larc.suffix)
    assert sp.check_output([binary], cwd=app, timeout=10).strip() == b"42"
    assert not (suite / ("suite" + larc.suffix)).exists()
    assert run(root, "workspace", "test", "-O2").stdout == "42\n"
    lock = app / "Lar.lock"
    original = lock.read_bytes()
    lock.write_bytes(b"stale")
    p = run(root, "workspace", "test", status=1)
    assert not p.stdout and "stale" in p.stderr and "my packages 例/client" in p.stderr
    assert lock.read_bytes() == b"stale"
    lock.unlink()
    assert "missing" in run(root, "workspace", "build", status=1).stderr
    assert not lock.exists()
    lock.write_bytes(original)
    (suite / "src/main.larp").write_text("task main() -> i64 { give 9; }")
    assert "my packages 例/suite" in run(root, "workspace", "test", status=1).stderr
    for member in (lib, app, suite):
        assert not list(member.glob(".larc-*"))

# A process argument is Unicode, including characters outside the active
# ANSI code page. Exercise both quoting and UTF-8 filesystem operations.
with tempfile.TemporaryDirectory(dir=".") as scratch:
    root = Path(scratch).resolve()
    src = root / "тест 例.larp"
    src.write_text("""
use std.os;
use std.fs;
task roundtrip() -> Result[text, text] {
    bind path = os::arg(0)?;
    bind data = os::arg(1)?;
    bind first = fs::write(path, data)?;
    bind second = fs::append(path, "!")?;
    when fs::size(path)? != first + second { give Err("size"); }
    give fs::read_text(path);
}
task main() -> i64 {
    match roundtrip() {
        Ok(value) { show value; give 0; }
        Err(msg) { show msg; give 1; }
    }
}
""")
    target = root / "данные 🌍.txt"
    data = '日本語 "quoted" 🌍 \\'
    for _ in range(2):
        result = run(root, "run", src, "--incremental", "--", target, data)
        assert result.stdout == data + "!\n", result
        assert target.read_bytes() == (data + "!").encode()
