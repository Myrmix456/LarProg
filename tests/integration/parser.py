from pathlib import Path
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()


def check(path, *options, status=0):
    p = sp.run([exe, path, *options], cwd=root, encoding="utf8",
               capture_output=True, timeout=15)
    assert p.returncode == status, (path, p)
    return p.stdout.splitlines()


with tempfile.TemporaryDirectory(dir=".") as d:
    work = Path(d).resolve()
    exe = work / ("parse.exe" if sys.platform == "win32" else "parse")
    sp.run([larc, "build", root/"bootstrap/parse.larp", "-O2"],
           cwd=work, check=True, timeout=300)
    corpus = sorted(p for folder in ("bootstrap", "examples", "std")
                    for p in (root/folder).rglob("*.lar*") if p.suffix in (".lar", ".larp"))
    for path in corpus:
        assert int(check(path)[0]) > 0
    sample = work/"case.larp"
    for bad in ["use a b c;", "task bad(x i64) -> i64 {}", "choice T {}", "task f() -> void {}",
                'extern "X" task bad() -> void;',
                "record R { x: ; }", "const value = ;", "task main() -> i64 {",
                "task main() -> i64 { give 1 + ; }", "const x = 1 < 2 < 3;",
                "const x = a[];", "const x = " + "("*150 + "1" + ")"*150 + ";"]:
        sample.write_text(bad, encoding="utf8")
        code, pos = map(int, check(sample, status=1))
        assert code in (202, 203, 505, 514) and 0 <= pos <= len(bad), bad
    program = '// 🌍\nconst X = 1 + 2 * 3 - 4;'
    sample.write_text(program, encoding="utf8")
    rows = check(sample, "--ast")
    n = int(rows[0])
    assert len(rows) == 1 + n*7
    tree = [None]
    for index in range(1, len(rows), 7):
        tree.append((rows[index], *map(int, rows[index+1:index+7])))

    def shape(node):
        kind, start, pivot, end, child, sibling, target = tree[node]
        assert start <= pivot < end <= len(sample.read_bytes())
        children = []
        while child:
            assert child < node
            children.append(shape(child))
            child = tree[child][5]
        if kind in ("literal", "binary"):
            kind = chr(sample.read_bytes()[pivot])
        return (kind, *children) if children else kind

    assert shape(n) == ("module", ("constant", ("binding",
        ("-", ("+", "1", ("*", "2", "3")), "4"))))
    sample.write_text("task f() -> i64 { give xs[i].field; }")
    assert check(sample, "--ast")[1::7] == [
        "type", "name", "name", "index", "field", "action", "block", "task", "module"]
    sample.write_text("task f() -> i64 { give xs[indices[i]].field; }")
    assert check(sample, "--ast")[1::7].count("index") == 2
    print("Parsed", len(corpus), "sources including parser.larp")
