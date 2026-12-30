"""Validate both the complete checked graph and the native object cache."""
import os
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

    def build(hit, value, opt="-O2", *, checked=False):
        result = sp.run([larc, "run", src, opt, "--incremental", "--profile"],
                        cwd=work, text=True, capture_output=True, timeout=100)
        assert not result.returncode and result.stdout.strip() == str(value), result
        assert ("object_cache_hit" if hit else "object_cache_miss") in result.stderr, result
        assert ("frontend_cache_hit" if checked else "frontend_cache_miss") in result.stderr, result
        assert ("load_parse" in result.stderr) != checked, result
        assert not list(work.glob(".larc-*"))

    build(False, 42)
    build(True, 42, checked=True)
    graph, = (work / ".lar-cache").glob("ir-*")
    graph.write_bytes(graph.read_bytes()[:-1])
    build(True, 42)
    entry, = (work / ".lar-cache").glob("obj-*")
    entry.write_bytes(b"truncated")
    build(False, 42, checked=True)
    build(True, 42, checked=True)
    first_object = entry.read_bytes()
    build(False, 42, "-O0")
    original = dep.stat()
    dep.write_text("pub task value() -> i64 { give 17; }")
    os.utime(dep, ns=(original.st_atime_ns, original.st_mtime_ns))
    previous = set((work / ".lar-cache").glob("obj-*"))
    build(False, 17)
    current, = set((work / ".lar-cache").glob("obj-*")) - previous
    current.write_bytes(first_object)
    build(False, 17, checked=True)
    dep.write_text("// Unchanged IR 🌍\npub task value() -> i64 { give 17; }", encoding="utf8")
    build(True, 17)
    build(True, 17, checked=True)
    dep.unlink()
    result = sp.run([larc, "run", src, "-O2", "--incremental", "--profile"],
                    cwd=work, capture_output=True, timeout=30)
    assert result.returncode and b"answer.larp" in result.stderr, result
    dep.write_text("pub task value() -> i64 { give missing; }")
    result = sp.run([larc, "run", src, "-O2", "--incremental", "--profile"],
                    cwd=work, capture_output=True, timeout=30)
    assert result.returncode and b"answer.larp" in result.stderr
    assert not list(work.glob(".larc-*"))

    # Package staging paths contain process IDs. Reuse must survive a new
    # staging directory while changes to a transitive source still invalidate it.
    for folder in ("demo", "dep", "base"):
        sp.run([larc, "new", folder, *([] if folder == "demo" else ["--lib"])],
               cwd=work, check=True, timeout=30)
    project = work / "demo"
    sp.run([larc, "add", "base", "../base"], cwd=work/"dep", check=True, timeout=30)
    (work / "dep/src/lib.larp").write_text("use base; pub task value() -> i64 { give base::answer(); }")
    sp.run([larc, "add", "dep", "../dep"], cwd=project, check=True, timeout=30)
    (project / "src/main.larp").write_text("use dep; task main() -> i64 { show dep::value(); give 0; }")
    for value, hit in [(42, False), (42, True), (24, False), (24, True)]:
        if value == 24 and not hit:
            (work / "base/src/lib.larp").write_text("pub task answer() -> i64 { give 24; }")
        result = sp.run([larc, "run", ".", "--profile", "--incremental"], cwd=project,
                        text=True, capture_output=True, timeout=100)
        assert not result.returncode and result.stdout.strip() == str(value), result
        assert ("frontend_cache_hit" if hit else "frontend_cache_miss") in result.stderr, result
        assert not list(project.glob(".larc-*"))
