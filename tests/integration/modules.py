"""Exercise the LarProg loader independently of the compiler's working directory."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()


def run(*args, status=0):
    p = sp.run(args, cwd=work, capture_output=True, encoding="utf8", timeout=60)
    assert p.returncode == status, (args, p)
    return p


def graph(path):
    lines = run(exe, path, root/"std").stdout.splitlines()
    assert len(lines) == 1 + 3*int(lines[0])
    assert len(set(lines[2::3])) == int(lines[0])
    return [(Path(p).name, int(n)) for p, n in zip(lines[1::3], lines[3::3])]


with tempfile.TemporaryDirectory(dir=".") as d:
    work = Path(d).resolve()
    exe = work / ("load.exe" if sys.platform == "win32" else "load")
    sp.run([larc, "build", root/"bootstrap/load.larp", "-O2"],
           cwd=work, check=True, timeout=300)
    assert graph(root/"examples/modules/main.larp") == [
        ("model.larp", 0), ("ratio.larp", 2), ("main.larp", 4)]
    for folder in ("examples", "bootstrap"):
        for path in (root/folder).rglob("*.larp"):
            assert graph(path)[-1][0] == path.name
    main = work/"main.larp"
    dep = work/"dep.larp"
    dep.write_text("pub const Size = 2; const Secret = 1;")
    main.write_text("// 🌍\nuse dep as d; use dep as e; const N = d::Size + e::Size;",
                    encoding="utf8")
    assert graph(main) == [("dep.larp", 0), ("main.larp", 2)]
    for code, source in [
        (503, "use missing;"),
        (507, "use dep; use dep;"),
        (509, "use dep; const N = dep::Secret;"),
        (510, "use dep; const N = dep::Missing;"),
        (511, "const N = missing::Size;"),
        (501, "use main;"),
    ]:
        main.write_text(source)
        path, actual, pos = run(exe, main, status=1).stdout.splitlines()
        assert int(actual) == code and 0 <= int(pos) <= len(source), (code, actual)
        assert f"E{code}" in run(larc, "check", main, "--compiler=c", "--lib", status=1).stderr
    main.write_text("use dep;")
    dep.write_text("use main;")
    assert run(exe, main, status=1).stdout.splitlines()[1] == "501"
    dep.write_bytes("// 🌍\nconst X = ;".encode())
    name, code, pos = run(exe, main, status=1).stdout.splitlines()
    assert Path(name) == dep and code == "202" and int(pos) == dep.read_bytes().index(b";")
    # Every old graph-wide limit can be crossed in the same compilation.
    for i in range(128):
        (work/f"f{i}.larp").write_text(f"use f{i+1};" if i < 127 else "")
    assert len(graph(work/"f0.larp")) == 128
    main.write_text("use f0;")
    assert len(graph(main)) == 129
    leaf = work / "f127.larp"
    main.write_text('use f0; task main() -> i64 { show "graph" + " works"; give 0; }')
    # A large single unit, including a literal beyond the old constant arena.
    leaf.write_text("//" + "x" * (1024*1024) + '\n' +
                    'task many() -> i64 { vary i = 0;\n' +
                    'i <- i + 1;\n' * 17000 + 'give i; }\nconst Label = "ok";')
    run(larc, "check", main)
    leaf.write_text("pub const End = 42;")
    assert run(larc, "run", main).stdout.strip() == "graph works"
    leaf.write_text("const Bad = ;")
    assert "f127.larp" in run(larc, "check", main, status=1).stderr
