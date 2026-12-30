"""Only reuse verified native objects with identical IR and compiler options."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "main.larp"
    dep = work / "answer.larp"
    src.write_text("use answer; task main() -> i64 { show answer::value(); give 0; }")
    dep.write_text("pub task value() -> i64 { give 42; }")

    def build(hit, value, opt="-O2"):
        result = sp.run([larc, "run", src, opt, "--incremental", "--profile"],
                        cwd=work, text=True, capture_output=True, timeout=100)
        assert not result.returncode and result.stdout.strip() == str(value), result
        assert ("object_cache_hit" if hit else "object_cache_miss") in result.stderr, result

    build(False, 42)
    build(True, 42)
    entry, = (work / ".lar-cache").glob("obj-*")
    entry.write_bytes(b"truncated")
    build(False, 42)
    build(True, 42)
    build(False, 42, "-O0")
    dep.write_text("pub task value() -> i64 { give 17; }")
    build(False, 17)
    dep.write_text("// IR is unchanged\npub task value() -> i64 { give 17; }")
    build(True, 17)
    dep.write_text("pub task value() -> i64 { give missing; }")
    result = sp.run([larc, "run", src, "--incremental"], cwd=work, capture_output=True, timeout=30)
    assert result.returncode and b"answer.larp" in result.stderr
    assert not list(work.glob(".larc-*"))
