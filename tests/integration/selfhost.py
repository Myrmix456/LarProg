"""Build two successive driver/compiler pairs from their LarProg sources."""
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
installed = Path(sys.argv[1]).resolve()
ext = installed.suffix


def run(driver, *args, status=0):
    p = sp.run([driver, *args], cwd=work, capture_output=True, timeout=180)
    assert p.returncode == status, (args, p.returncode, p.stdout[-500:], p.stderr[-1000:])
    return p


def compare(path, samples):
    current = path.read_bytes()
    if not current:
        raise AssertionError(f"empty artifact: {path.name}")
    original = samples.setdefault(path.name, current)
    if current != original:
        first = next((i for i, (a, b) in enumerate(zip(original, current)) if a != b),
                     min(len(original), len(current)))
        raise AssertionError(
            f"{path.name} differs at offset {first:#x}, sizes {len(original)}/{len(current)}, "
            f"SHA-256 {sha256(original).hexdigest()} vs {sha256(current).hexdigest()}")
    return current


with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    previous = installed
    samples = {}
    source = root / "examples/generics.larp"
    for generation in ("third stage", "fourth stage"):
        dest = work / generation
        run(previous, "selfhost", dest, "--emit-ir")
        driver = dest / installed.name
        assert (dest / "larc.paths").read_bytes() == (installed.parent / "larc.paths").read_bytes()
        for name in ("larc", "larc-check"):
            compare(dest / (name + ext), samples)
            ir = compare(dest / (name + ".ll"), samples)
            assert ir.startswith(b"; LarProg hosted") and b"define i32 @main" in ir
        assert not run(driver, "check", root / "bootstrap/larc.larp").stdout
        assert not run(driver, "check", root / "bootstrap/check.larp").stdout
        assert run(driver, "fmt", source).stdout == run(previous, "fmt", source).stdout
        assert run(driver, "run", source).stdout.splitlines() == [b"score", b"42", b"LP", b"1"]
        error = run(driver, "check", root / "tests/negative/E301.larp", status=1)
        assert b"expected bool, found i64" in error.stderr and not error.stdout
        assert b"new directory" in run(driver, "selfhost", dest, status=1).stderr
        previous = driver

    for name, data in sorted(samples.items()):
        print(f"{sha256(data).hexdigest()}  {name}")

    # A missing sibling must not silently route requests to the seed or a
    # globally configured checker. No installation files are modified.
    (work / "isolated").mkdir()
    shutil.copy2(previous.parent / "larc.paths", work)
    isolated = work / "isolated" / installed.name
    shutil.copy2(previous, isolated)
    assert run(isolated, "--version").stdout.startswith(b"larc ")
    # A config in the working directory is not a trusted fallback.
    assert b"larc.paths" in run(isolated, "check", source, status=1).stderr
    config = isolated.parent / "larc.paths"
    config.write_bytes(b"LarProgPaths1\nrelative\n")
    assert b"invalid larc.paths" in run(isolated, "check", source, status=1).stderr
    shutil.copy2(previous.parent / "larc.paths", config)
    assert run(isolated, "check", source, status=1 if ext else 127).stderr
    failed = work / "failed"
    run(isolated, "selfhost", failed, status=1)
    assert not failed.exists()
    assert not list(work.glob(".larc-*"))
