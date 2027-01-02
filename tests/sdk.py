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
    first, second = work / "first sdk Проверка 🌍", work / "new sdk"

    def run(*args, fail=False, folder=work, data=b''):
        p = sp.run(args, cwd=folder, input=data, capture_output=True, timeout=180)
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
        report = work / "source/stage4.json"
        tamper(report, "install")
        # A rehashed report from another build must still be rejected.
        manifest = work / "source/manifest.json"
        raw_report, raw_manifest = report.read_bytes(), manifest.read_bytes()
        for key in ("revision", "compiler", "version", "platform", "installer_sha256", "objects"):
            evidence = json.loads(raw_report)
            evidence["provenance"][key] = {} if key == "objects" else "wrong"
            report.write_bytes(json.dumps(evidence).encode())
            altered = dict(metadata, report_sha256=hashlib.sha256(report.read_bytes()).hexdigest())
            manifest.write_bytes(json.dumps(altered).encode())
            setup("install", first, True)
            assert not first.exists()
        report.write_bytes(raw_report)
        manifest.write_bytes(raw_manifest)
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
    assert run(driver, "--version").stdout.decode().strip() == metadata["compiler"]
    src = work / "hello.larp"
    src.write_text('use std.math; task main() -> i64 { show math::max(41,42); give 0; }')
    assert run(driver, "run", src).stdout.strip() == b"42"
    assert b"source build" in run(driver, "test", fail=True).stderr
    assert b"source build" in run(driver, "check", src, "--compiler=c", fail=True).stderr
    run(driver, "lint", src)
    run(driver, "check", src)
    src.write_bytes(run(driver, "fmt", src).stdout)
    assert run(driver, "fmt", src).stdout == src.read_bytes()

    # Build and run a C bridge from the installed driver, without any
    # compiler source, CMake files or objects from the build directory.
    bridge = work / "bridge.c"
    bridge.write_text("long long plus_one(long long x) { return x + 1; }")
    src.write_text('extern "C" task plus_one(x: i64) -> i64;\n'
                   'task main() -> i64 { unsafe { show plus_one(41); } give 0; }')
    run(driver, "build", src, "--link", bridge.name)
    assert run(src.with_suffix(driver.suffix)).stdout.strip() == b"42"

    # A working SDK needs the stdio server as well as a launchable compiler.
    def frame(method, number=None, **params):
        request = dict(jsonrpc="2.0", method=method, params=params)
        if number is not None:
            request["id"] = number
        body = json.dumps(request).encode()
        return f"Content-Length: {len(body)}\r\n\r\n".encode() + body

    client = (frame("initialize", 1, rootUri=work.as_uri(), capabilities={}) +
              frame("initialized") + frame("shutdown", 2) + frame("exit"))
    replies = run(driver, "lsp", data=client).stdout
    received = {}
    while replies:
        header, replies = replies.split(b"\r\n\r\n", 1)
        size = int(header.split(b":", 1)[1])
        message = json.loads(replies[:size])
        replies = replies[size:]
        if "id" in message:
            received[message["id"]] = message["result"]
    assert received[1]["capabilities"]["renameProvider"] and received[2] is None

    run(driver, "new", "base", "--lib")
    run(driver, "new", "client")
    project = work / "client"
    run(driver, "add", "base", "../base", folder=project)
    (project / "src/main.larp").write_text(
        "use base; task main() -> i64 { show base::answer(); give 0; }")
    (work / "Lar.workspace").write_text("package base\ntest client\n")
    lock = (project / "Lar.lock").read_bytes()
    assert run(driver, "workspace", "test").stdout.strip() == b"42"
    assert (project / "Lar.lock").read_bytes() == lock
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
