"""Source-build identity shared by Stage 4 and preview packaging."""
from pathlib import Path
import os
import shutil
import subprocess as sp

from install_sdk import digest, host

ROOT = Path(__file__).resolve().parents[1]


def clean_revision():
    # Allow verification of exported sources and work in progress, but
    # never give either a clean revision eligible for a preview archive.
    if not (ROOT / ".git").exists() or not shutil.which("git"):
        return None
    env = os.environ.copy()
    # Windows CTest drops empty environment values. Git requires an
    # explicit value (including the empty string) for each forwarded key.
    if os.name == "nt":
        for key in list(env):
            if key.startswith("GIT_CONFIG_KEY_") and key[15:].isdigit():
                env.setdefault("GIT_CONFIG_VALUE_" + key[15:], "")
    if sp.check_output(["git", "status", "--porcelain", "--untracked-files=normal"],
                       cwd=ROOT, env=env, timeout=60):
        return None
    return sp.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, env=env,
                           text=True, timeout=30).strip()


def object_inventory(support, compiler):
    lines = (support.parent / "sdk-objects.txt").read_text(encoding="utf8").splitlines()
    if not lines or lines[0] != compiler:
        raise ValueError("CMake version does not match the compiler")
    expected = lines[1:]
    actual = sorted(path.name for path in support.glob("*.o"))
    if not expected or sorted(expected) != actual:
        raise ValueError(f"runtime object inventory mismatch: expected {sorted(expected)}, got {actual}")
    return {"support/" + name: digest(support / name) for name in actual}


def identify(driver):
    paths = driver.with_name("larc.paths").read_text(encoding="utf8").splitlines()
    if (len(paths) != 9 or paths[0] != "LarProgPaths1" or paths[6] == "BinarySDK"
            or Path(paths[1]).resolve() != ROOT):
        raise ValueError("expected a local source build")
    backend, seed, support = (Path(paths[i]) for i in (2, 3, 7))
    kind = "zig" if backend.stem.lower() == "zig" else "clang"
    version = sp.check_output([backend, "version" if kind == "zig" else "--version"],
                              text=True, timeout=30).splitlines()[0]
    versions = [sp.check_output([tool, "--version"], text=True, timeout=30).strip()
                for tool in (seed, driver)]
    if not versions[0].startswith("larc ") or versions[0] != versions[1]:
        raise ValueError("compiler version mismatch between seed and self-hosted driver")
    objects = object_inventory(support, versions[0])
    return dict(revision=clean_revision(), platform=host(), backend=kind, version=version,
                compiler=versions[0], objects=objects,
                installer_sha256=digest(ROOT / "scripts/install_sdk.py"))
