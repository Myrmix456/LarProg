"""Install a verified LarProg SDK in a new, user-owned directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def check_path(path):
    info = path.lstat()
    if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise ValueError(f"links are not supported: {path}")
    if not (stat.S_ISDIR(info.st_mode) or stat.S_ISREG(info.st_mode)):
        raise ValueError(f"unexpected file type: {path}")


def inventory(root):
    check_path(root)
    result = {}
    pending = [root]
    while pending:
        for path in pending.pop().iterdir():
            check_path(path)
            if path.is_dir():
                pending.append(path)
            else:
                result[path.relative_to(root).as_posix()] = digest(path)
    return result


def host():
    return sys.platform + "-" + platform.machine().lower().replace("amd64", "x86_64")


def verify(root, expected):
    actual = inventory(root)
    if actual != expected:
        bad = sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))
        raise ValueError(f"file inventory mismatch: {bad[:5]}")


def manifest(source):
    check_path(source / "install.py")
    check_path(source / "manifest.json")
    metadata = json.loads((source / "manifest.json").read_text(encoding="utf8"))
    if metadata["platform"] != host():
        raise ValueError("SDK platform mismatch")
    if metadata["backend"] not in ("zig", "clang") or not re.fullmatch("[0-9a-f]{40}", metadata["revision"]):
        raise ValueError("invalid backend or source revision")
    if metadata["installer_sha256"] != digest(source / "install.py"):
        raise ValueError("installer checksum mismatch")
    if metadata["stage4"]:
        report = source / "stage4.json"
        check_path(report)
        if metadata["report_sha256"] != digest(report):
            raise ValueError("Stage 4 checksum mismatch")
        evidence = json.loads(report.read_text(encoding="utf8"))
        identity = evidence.get("provenance", {})
        for key in ("platform", "revision", "backend", "version", "compiler", "installer_sha256"):
            if not metadata.get(key) or metadata[key] != identity.get(key):
                raise ValueError("Stage 4 provenance mismatch: " + key)
        objects = {k: v for k, v in metadata["files"].items() if k.startswith("support/")}
        if not objects or identity.get("objects") != objects:
            raise ValueError("Stage 4 runtime mismatch")
        artifact = evidence["artifacts"]
        for name in ("larc", "larc-check"):
            binary = name + (".exe" if os.name == "nt" else "")
            if metadata["files"]["bin/" + binary] != artifact[binary]:
                raise ValueError("Stage 4 binary mismatch")
    verify(source / "payload", metadata["files"])
    return metadata


def resolve_backend(metadata, backend):
    tool = shutil.which(backend or metadata["backend"])
    if not tool:
        raise ValueError("install the required backend: " + metadata["backend"])
    flag = "version" if metadata["backend"] == "zig" else "--version"
    version = subprocess.check_output([tool, flag], text=True, timeout=20).splitlines()[0]
    if version != metadata["version"]:
        raise ValueError("expected backend " + metadata["version"] + ", found " + version)
    return Path(tool).absolute()


def configuration(root, backend, python):
    # Source-only slots are rejected by the driver in BinarySDK mode.
    entries = ["LarProgPaths1", root, backend, root, root, root, "BinarySDK", root / "support", python]
    lines = [p.as_posix() if isinstance(p, Path) else p for p in entries]
    if any("\n" in line or "\r" in line or len(line.encode()) > 32766 for line in lines):
        raise ValueError("invalid path")
    return ("\n".join(lines) + "\n").encode()


def install(source, target, backend):
    metadata = manifest(source)
    if os.path.lexists(target):
        raise ValueError("choose a new directory for each installation")
    tool = resolve_backend(metadata, backend)
    python = Path(sys.executable).absolute()
    config = configuration(target, tool, python)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        # Keep the requested basename in the smoke test. An ASCII-only
        # staging path can otherwise mask Unicode path regressions.
        stage = Path(tmp) / 'sdk' / target.name
        shutil.copytree(source / "payload", stage)
        verify(stage, metadata["files"])
        suffix = ".exe" if os.name == "nt" else ""
        for name in ("larc", "larc-check"):
            (stage / "bin" / (name + suffix)).chmod(0o755)
        paths = stage / "bin/larc.paths"
        paths.write_bytes(configuration(stage, tool, python))
        driver = stage / "bin" / ("larc" + suffix)
        sample = Path(tmp) / "probe.larp"
        sample.write_text("use std.math; task main() -> i64 { show math::max(41,42); give 0; }")
        out = subprocess.check_output([driver, "run", sample], cwd=tmp, timeout=120)
        if out.strip() != b"42":
            raise ValueError("installed compiler failed its smoke test")
        paths.write_bytes(config)
        files = {**metadata["files"], "bin/larc.paths": digest(paths)}
        verify(stage, files)
        receipt = {"revision": metadata["revision"], "files": files,
                   "backend_sha256": digest(tool), "python_sha256": digest(python)}
        (stage / ".larprog-sdk.json").write_text(json.dumps(receipt), encoding="utf8")
        if os.path.lexists(target):
            raise ValueError("target appeared during installation")
        stage.rename(target)


def installed(root):
    check_path(root)
    receipt = root / ".larprog-sdk.json"
    check_path(receipt)
    record = json.loads(receipt.read_text(encoding="utf8"))
    files = record["files"]
    if "bin/larc.paths" not in files or receipt.name in files:
        raise ValueError("missing SDK receipt")
    verify(root, {**files, receipt.name: digest(receipt)})
    return record


def check_release(source, root):
    metadata = manifest(source)
    record = installed(root)
    files = record["files"].copy()
    del files["bin/larc.paths"]
    if metadata["revision"] != record["revision"] or metadata["files"] != files:
        raise ValueError("installed release differs from the supplied SDK")
    return metadata, record


def audit(source, root):
    metadata, record = check_release(source, root)
    config = (root / "bin/larc.paths").read_bytes()
    lines = config.decode().splitlines()
    if len(lines) != 9:
        raise ValueError("invalid SDK configuration")
    backend, python = Path(lines[2]), Path(lines[8])
    if not backend.is_absolute() or not python.is_absolute() or not python.is_file():
        raise ValueError("missing or invalid installed tools")
    if config != configuration(root, backend, python):
        raise ValueError("incorrect SDK configuration or relocated directory")
    if digest(backend) != record["backend_sha256"] or digest(python) != record["python_sha256"]:
        raise ValueError("the installed backend or Python executable changed")
    print("verified", record["revision"], metadata["platform"])


def remove(source, root):
    _, record = check_release(source, root)
    files = record["files"]
    # Only remove directories implied by owned files. A user-created empty
    # directory can have an SDK directory as its parent. Retain both.
    owned = set()
    for name in files:
        path = root / name
        owned.update(root / p for p in Path(name).parents if p != Path("."))
        path.unlink()
    for path in sorted(owned, key=lambda p: len(p.parts), reverse=True):
        if not any(path.iterdir()):
            path.rmdir()
    receipt = root / ".larprog-sdk.json"
    receipt.unlink()
    if not any(root.iterdir()):
        root.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["install", "verify", "remove"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--backend")
    args = parser.parse_args()
    try:
        target = args.directory.absolute()
        if target.is_symlink():
            raise ValueError("refusing a linked directory")
        if args.command == "install":
            install(Path(__file__).resolve().parent, target, args.backend)
            sys.stdout.reconfigure(errors="backslashreplace")
            print(target / "bin")
        elif args.command == "verify":
            audit(Path(__file__).resolve().parent, target)
        else:
            remove(Path(__file__).resolve().parent, target)
    except (ValueError, KeyError, TypeError, IndexError, OSError, subprocess.SubprocessError) as error:
        parser.error(str(error))
