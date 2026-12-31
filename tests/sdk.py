"""Verify preview integrity, installation, rollback and safe removal."""
import hashlib
import json
import os
from pathlib import Path
import subprocess as sp
import sys
import tempfile
import zipfile

archive = Path(sys.argv[1]).resolve()
if not __debug__:
    raise RuntimeError("SDK checks require Python assertions")
checksum = Path(str(archive) + ".sha256").read_text().split()
if checksum != [hashlib.sha256(archive.read_bytes()).hexdigest(), archive.name]:
    raise ValueError("unexpected archive checksum or file name")
with tempfile.TemporaryDirectory() as temp:
    work = Path(temp)
    with zipfile.ZipFile(archive) as package:
        package.extractall(work / "source")
    installer = work / "source/install.py"
    assert (work / "source/verify_sdk.py").read_bytes() == Path(__file__).read_bytes()
    metadata = json.loads((work / "source/manifest.json").read_bytes())
    first, second = work / "first sdk", work / "new sdk"

    def run(*args, fail=False):
        p = sp.run(args, cwd=work, capture_output=True, timeout=180)
        if (p.returncode != 0) != fail:
            raise RuntimeError((args, p.returncode, p.stdout, p.stderr))
        return p

    def setup(command, path, fail=False):
        options = []
        if command == "install" and "LARPROG_SDK_BACKEND" in os.environ:
            options = ["--backend", os.environ["LARPROG_SDK_BACKEND"]]
        return run(sys.executable, "-I", installer, command, path, *options, fail=fail)

    def tamper(path, command):
        data = path.read_bytes()
        path.write_bytes(data + b" ")
        try:
            setup(command, first, True)
        finally:
            path.write_bytes(data)

    original = work / "source/payload/LICENSE"
    tamper(original, "install")
    tamper(installer, "install")
    if metadata["stage4"]:
        tamper(work / "source/stage4.json", "install")
    run(sys.executable, "-I", installer, "install", first, "--backend", work / "missing", fail=True)
    assert not first.exists()
    setup("install", first)
    assert metadata["revision"].encode() in setup("verify", first).stdout
    setup("install", first, True)
    setup("install", second)
    setup("verify", second)
    setup("remove", second)
    assert not second.exists()
    driver = first / "bin" / ("larc.exe" if os.name == "nt" else "larc")
    src = work / "hello.larp"
    src.write_text('task main() -> i64 { show "installed"; give 0; }')
    assert run(driver, "run", src).stdout.strip() == b"installed"
    assert b"source build" in run(driver, "test", fail=True).stderr
    assert b"source build" in run(driver, "check", src, "--compiler=c", fail=True).stderr
    run(driver, "lint", src)
    setup("verify", first)
    tamper(first / "bin/larc.paths", "verify")
    tamper(first / "LICENSE", "remove")
    first.rename(second)
    setup("verify", second, True)
    second.rename(first)
    if os.name != "nt":
        link = first / "loop"
        link.symlink_to(first, target_is_directory=True)
        setup("remove", first, True)
        link.unlink()
    extra = first / "personal.txt"
    extra.write_bytes(b"keep")
    setup("remove", first, True)
    receipt = first / ".larprog-sdk.json"
    data = receipt.read_bytes()
    forged = json.loads(data)
    forged["files"][extra.name] = hashlib.sha256(extra.read_bytes()).hexdigest()
    receipt.write_text(json.dumps(forged))
    setup("remove", first, True)
    receipt.write_bytes(data)
    assert extra.read_bytes() == b"keep" and driver.is_file()
    extra.unlink()
    personal = first / "bin/personal"
    personal.mkdir()
    setup("remove", first)
    assert personal.is_dir() and not driver.exists() and not receipt.exists()
