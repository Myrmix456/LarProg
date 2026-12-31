"""Verify preview integrity, installation, rollback and safe removal."""
import hashlib
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import zipfile

archive = Path(sys.argv[1]).resolve()
assert hashlib.sha256(archive.read_bytes()).hexdigest() == Path(str(archive) + ".sha256").read_text().split()[0]
with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    with zipfile.ZipFile(archive) as package:
        package.extractall(work / "source")
    installer = work / "source/install.py"
    first, second = work / "first sdk", work / "new sdk"

    def run(*args, fail=False):
        p = sp.run(args, cwd=work, capture_output=True, timeout=180)
        if (p.returncode != 0) != fail:
            raise RuntimeError((args, p.returncode, p.stdout, p.stderr))
        return p

    def setup(command, path, fail=False):
        return run(sys.executable, "-I", installer, command, path, fail=fail)

    original = work / "source/payload/LICENSE"
    data = original.read_bytes()
    original.write_bytes(data + b"x")
    setup("install", first, True)
    assert not first.exists()
    original.write_bytes(data)
    setup("install", first)
    setup("install", first, True)
    setup("install", second)
    setup("remove", second)
    assert not second.exists()
    driver = first / "bin" / ("larc.exe" if os.name == "nt" else "larc")
    src = work / "hello.larp"
    src.write_text('task main() -> i64 { show "installed"; give 0; }')
    assert run(driver, "run", src).stdout.strip() == b"installed"
    assert b"source build" in run(driver, "test", fail=True).stderr
    assert b"source build" in run(driver, "check", src, "--compiler=c", fail=True).stderr
    run(driver, "lint", src)
    extra = first / "personal.txt"
    extra.write_bytes(b"keep")
    setup("remove", first, True)
    assert extra.read_bytes() == b"keep" and driver.is_file()
    extra.unlink()
    setup("remove", first)
    assert not first.exists()
