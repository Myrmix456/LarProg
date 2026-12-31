"""Install a verified LarProg SDK in a new, user-owned directory."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tempfile


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def inventory(root):
    result = {}
    for path in root.rglob("*"):
        if path.is_symlink() or getattr(path, "is_junction", lambda: False)():
            raise ValueError(f"links are not supported: {path}")
        if path.is_file():
            result[path.relative_to(root).as_posix()] = digest(path)
    return result


def host():
    return sys.platform + "-" + platform.machine().lower().replace("amd64", "x86_64")


def verify(root, expected):
    actual = inventory(root)
    if actual != expected:
        bad = sorted(k for k in actual.keys() | expected.keys() if actual.get(k) != expected.get(k))
        raise ValueError(f"file inventory mismatch: {bad[:5]}")


def install(source, target, backend):
    metadata = json.loads((source / "manifest.json").read_text(encoding="utf8"))
    if metadata["platform"] != host():
        raise ValueError("SDK platform mismatch")
    verify(source / "payload", metadata["files"])
    tool = shutil.which(backend or metadata["backend"])
    if not tool:
        raise ValueError("install the required backend: " + metadata["backend"])
    flag = "version" if metadata["backend"] == "zig" else "--version"
    version = subprocess.check_output([tool, flag], text=True, timeout=20).splitlines()[0]
    if version != metadata["version"]:
        raise ValueError("expected backend " + metadata["version"] + ", found " + version)
    if target.exists() or target.is_symlink():
        raise ValueError("choose a new directory for each installation")
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        stage = Path(tmp) / "sdk"
        shutil.copytree(source / "payload", stage)
        verify(stage, metadata["files"])
        suffix = ".exe" if os.name == "nt" else ""
        for name in ("larc", "larc-check"):
            (stage / "bin" / (name + suffix)).chmod(0o755)
        # Source-only slots are rejected by the driver in BinarySDK mode.
        def configure(root):
            entries = ["LarProgPaths1", root, Path(tool).absolute(), root, root, root,
                       "BinarySDK", root / "support", Path(sys.executable).absolute()]
            lines = [p.as_posix() if isinstance(p, Path) else p for p in entries]
            if any("\n" in line or "\r" in line for line in lines):
                raise ValueError("invalid path")
            (stage / "bin/larc.paths").write_bytes(("\n".join(lines) + "\n").encode())

        configure(stage)
        driver = stage / "bin" / ("larc" + suffix)
        sample = Path(tmp) / "probe.larp"
        sample.write_text("use std.math; task main() -> i64 { show math::max(41,42); give 0; }")
        out = subprocess.check_output([driver, "run", sample], cwd=tmp, timeout=120)
        if out.strip() != b"42":
            raise ValueError("installed compiler failed its smoke test")
        configure(target)
        receipt = {"revision": metadata["revision"], "files": inventory(stage)}
        (stage / ".larprog-sdk.json").write_text(json.dumps(receipt), encoding="utf8")
        stage.rename(target)


def remove(root):
    receipt = root / ".larprog-sdk.json"
    files = json.loads(receipt.read_text(encoding="utf8"))["files"]
    if "bin/larc.paths" not in files:
        raise ValueError("missing SDK receipt")
    verify(root, {**files, receipt.name: digest(receipt)})
    # Never recursively remove a user directory. Preserve untracked folders.
    for path in sorted(root.rglob("*"), reverse=True):
        if path.is_file() and path.relative_to(root).as_posix() in files:
            path.unlink()
        elif path.is_dir() and not any(path.iterdir()):
            path.rmdir()
    receipt.unlink()
    if not any(root.iterdir()):
        root.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["install", "remove"])
    parser.add_argument("directory", type=Path)
    parser.add_argument("--backend")
    args = parser.parse_args()
    try:
        target = args.directory.absolute()
        if target.is_symlink():
            raise ValueError("refusing a linked directory")
        if args.command == "install":
            install(Path(__file__).resolve().parent, target, args.backend)
            print(target / "bin")
        else:
            remove(target)
    except (ValueError, KeyError, OSError, subprocess.SubprocessError) as error:
        parser.error(str(error))
