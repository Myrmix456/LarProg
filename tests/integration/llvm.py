"""Compile the bootstrap backend's own IR, then run its output on real programs."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc, compiler = (Path(arg).resolve() for arg in sys.argv[1:])
zig = compiler.stem == "zig"
cc = [compiler, "cc"] if zig else [compiler]
windows = sys.platform == "win32"
ext = ".exe" if windows else ""
entry = root / "bootstrap/check.larp"


def run(*args, stdin="", status=0):
    p = sp.run(args, cwd=work, input=stdin, encoding="utf8", capture_output=True, timeout=300)
    assert p.returncode == status, (args, p.returncode, p.stdout[-500:], p.stderr[-2000:])
    return p.stdout


def emit(exe, path, *flags):
    return run(exe, path, "--std", root/"std", "--llvm", *flags)


def link(ir, name, extra=()):
    source = work / (name + ".ll")
    source.write_text(ir, encoding="utf8")
    exe = work / (name + ext)
    run(*cc, "-Wno-override-module", source, *objects, *extra, *libs, "-o", exe)
    return exe


with tempfile.TemporaryDirectory(dir=".") as d:
    work = Path(d).resolve()
    run(larc, "build", entry, "--compiler=c", "-O2")
    first = work / ("check" + ext)
    objects = []
    libs = ["-pthread"]
    if windows:
        libs = ["-lws2_32" if zig else "-Wl,ws2_32.lib"]
    for path in ["std/string", "std/io", "std/mem", "std/platform", "runtime/fault",
                 "std/thread", "std/sync", "std/net"]:
        obj = work / (Path(path).name + (".obj" if windows else ".o"))
        run(*cc, "-c", root / (path + ".c"), "-o", obj)
        objects.append(obj)

    ir = emit(first, entry)
    second = link(ir, "stage2")
    assert emit(second, entry) == ir, "bootstrap LLVM IR did not reach a fixed point"
    # The default driver must use the installed stage 2, even outside the checkout.
    src = root/"examples/modules/main.larp"
    expected_ir = emit(second, src)
    assert expected_ir.startswith("; LarProg hosted")
    run(larc, "build", src, "--emit-ir", "-O2")
    assert (work/"main.ll").read_text(encoding="utf8") == expected_ir
    assert run(work/("main" + ext), stdin="2\n") == "score\n43\n"
    assert run(larc, "run", src, "--emit-ir", stdin="0\n") == "zero denominator\n"
    assert (work/"main.ll").read_text(encoding="utf8") == expected_ir
    assert run(larc, "run", src, "--compiler=c", stdin="2\n") == "score\n43\n"
    unit = work/"source with spaces.larp"
    unit.write_bytes('task main() -> i64 {\r\n\tshow "Привет"; give true;\r\n}\r\n'.encode())
    raw = run(second, unit, status=1).splitlines()
    assert raw == [str(unit), "301", str(unit.read_bytes().index(b"true"))], raw
    pretty = run(second, unit, "--diagnostics", status=1)
    assert ':2:28: E301 type mismatch (expected i64, found bool)' in pretty, pretty
    assert pretty.splitlines()[1:3] == ['\tshow "Привет"; give true;', '\t' + ' '*20 + '^'], pretty
    p = sp.run([larc, "build", unit], cwd=work, capture_output=True, encoding="utf8", timeout=60)
    assert p.returncode == 1 and not p.stdout and p.stderr == pretty, p
    assert run(larc, "check", entry) == ""
    assert run(larc, "check", root/"examples/modules/ratio.larp", "--lib") == ""
    for flags in [[], ["--compiler=larprog"]]:
        p = sp.run([larc, "check", unit, *flags], cwd=work, capture_output=True, encoding="utf8", timeout=60)
        assert p.returncode == 1 and not p.stdout and p.stderr == pretty, p
    bad = root/"tests/memory/E411.larp"
    for cmd in ("run", "build"):
        p = sp.run([larc, cmd, bad, "--emit-ir"], cwd=work, capture_output=True, timeout=60)
        assert p.returncode == 1 and b"E411" in p.stderr and not p.stdout, p
    assert not (work/"E411.ll").exists() and not list(work.glob(".larc-*"))
    assert "@main(" not in emit(second, root/"examples/modules/ratio.larp", "--lib")
    assert run(second, root/"tests/memory/E411.larp", "--llvm", status=1).splitlines()[1] == "411"

    sample = work / "generic.larp"
    sample.write_text(r'''
task twice[T](x: T) -> T { give x + x; }
task relay[T](x: T) -> T { give twice[T](x); }
const Banner = "Л" + "П";
task main() -> i64 {
    show relay[text](Banner);
    show relay[i64](21);
    give 0;
}
''', encoding="utf8")
    assert run(link(emit(second, sample), "generic")) == "ЛПЛП\n42\n"
    sample.write_text("task bad[T](a:T) -> T { give a + a; } "
                      "task main() -> i64 { show bad[bool](true); give 0; }")
    for mode in [[], ["--mir"], ["--llvm"]]:
        assert run(second, sample, *mode, status=1).splitlines()[1] == "301"

    for name, stdin, expected in [
        ("generics", "", "score\n42\nLP\n1"),
        ("constants", "", "LarProg\n42"),
        ("main", "", "LarProg\n37"),
        ("allocator", "", "17\n0\n42"),
        ("typed_memory", "", "name\n7\nend\n42\n0\n2"),
        ("text", "LP\n", 'Привет, LP\n3\n7\n127757\n🌍\n1\n0\na\t"b"'),
        ("edit", "", "10\n4\n2\nLP!"),
        ("branches", "", "42\n43"),
        ("match", "", "42\nLarProg\n1\nclosed"),
        ("choice", "", "1\n0\n2"),
        ("result", "0\n", "division by zero\ndone"),
        ("modules/main", "2\n", "score\n43"),
        ("ffi", "", "7\n-42\n42"),
        ("threads", "", "42"),
        ("sync", "", "4000"),
        ("network", "", "255"),
    ]:
        path = root/"examples"/(name + ".larp")
        code = emit(second, path)
        extra = [root/"examples/ffi.c"] if name == "ffi" else []
        exe = link(code, "test_" + name.replace("/", "_"), extra)
        assert run(exe, stdin=stdin) == expected + "\n", name
        if name == "modules/main":
            assert run(exe, stdin="0\n") == "zero denominator\n"
