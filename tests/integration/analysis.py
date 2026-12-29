"""Differential checks for the independent LarProg analysis passes."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()


def check(path, *args, status=0):
    p = sp.run([exe, path, "--std", root/"std", *args], cwd=work, encoding="utf8",
               capture_output=True, timeout=30)
    assert p.returncode == status, (path, p)
    return p.stdout.splitlines()


def reject(path, code):
    name, result, pos = check(path, status=1)
    assert int(result) == code, (path, code, name, result, pos)
    assert 0 <= int(pos) <= Path(name).stat().st_size
    ref = sp.run([larc, "check", path, "--compiler=c"], capture_output=True, timeout=30)
    assert ref.returncode == 1 and f"E{code}".encode() in ref.stderr, (path, ref)


with tempfile.TemporaryDirectory(dir=".") as d:
    work = Path(d).resolve()
    exe = work / ("check.exe" if sys.platform == "win32" else "check")
    sp.run([larc, "build", root/"bootstrap/check.larp", "-O2"],
           cwd=work, check=True, timeout=300)
    sample = work/"main.larp"
    sample.write_text("task f(x: i64) -> i64 { when true { bind a = x; } "
                      "else { bind a = 0; } give x; } task main() -> i64 { give f(1); }")
    rows = check(sample, "--symbols")
    assert len(rows) == 20 and sorted(rows[3::4]) == ["a", "a", "f", "main", "x"]
    assert len({rows[i] for i in range(0, len(rows), 4) if rows[i+3] == "a"}) == 2
    sample.write_text("task main() -> i64 { bind x = 1; when true { bind x = 2; } give x; }")
    reject(sample, 303)
    for path in sorted((root/"tests/negative").glob("E*.larp")):
        reject(path, int(path.stem[1:]))
    for code, src in [
        (349, "record R[T] { x:T; } task main() -> i64 { bind b = heap[R[text]](1); give 0; }"),
        (349, "task main() -> i64 { bind a = arena[[text;2]](1); bind b = alloc(a, 1); give 0; }"),
        (323, "record R { x:i64; y:i64; } task main() -> i64 { bind b: [R;4097] = [R(1,2)]; give 0; }"),
        (301, "record Box[T] { x:T; } task main() -> i64 { give Box[bool](true).x; }"),
        (301, "task main() -> i64 { bind xs = [1, false]; give 0; }"),
        (301, "task main() -> i64 { give f(false); } task f(x:i64) -> i64 {give x;}"),
        (308, "task main() -> i64 { give f(); } task f(x:i64) -> i64 {give x;}"),
        (307, "task main() -> i64 { give absent(1); }"),
        (309, "task main() -> i64 { give 0; show 1; }"),
        (313, "task main(x: i64) -> i64 { give x; }"),
        (302, "task main() -> i64 { bind x = y; bind y = 1; give x; }"),
    ]:
        sample.write_text(src)
        reject(sample, code)
    for path in sorted((root/"tests/memory").glob("E*.larp")):
        reject(path, int(path.stem[1:]))
    for code, body in [
        (403, "bind a = [1]; bind m = edit(a);"),
        (407, "bind a = heap(1); bind m = borrow(a); free(a);"),
        (410, "bind a = arena(1); bind b = alloc(a, 1); free(b);"),
        (413, "bind a = heap(1); when true { free(a); } else { bind b = move(a); } show a[0];"),
        (416, "vary a = heap(1); a <- a;"),
        (420, "vary a = [1,2,3]; bind m = edit(a[1:]); show a[2];"),
        (423, "bind a = heap(1); cycle read() > 0 { free(a); }"),
    ]:
        sample.write_text("task main() -> i64 { " + body + " give 0; }")
        reject(sample, code)
    prefix = ("task pair(a: mut []i64, b: []i64) -> i64 { give a[0]+b[0]; } "
              "task main() -> i64 { const Mid = 1+1; vary a = [1,2,3]; give ")
    sample.write_text(prefix + "pair(edit(a[:Mid]), a[Mid:]); }")
    check(sample)
    for args in ("edit(a[:2]), a[1:]", "edit(a[:read()]), a[2:]", "edit(a[:2]), a[2:a[0]]"):
        sample.write_text(prefix + "pair(" + args + "); }")
        reject(sample, 419)
    prefix = ("choice C { A; B; } task main() -> i64 { bind b = heap(1); "
              "match C.A { A { free(b); ")
    sample.write_text(prefix + "give 0; } B {} } give b[0]; }")
    check(sample)
    sample.write_text(prefix + "} B {} } give b[0]; }")
    reject(sample, 411)
    check(root/"bootstrap/check.larp")
    # Aa and BB have identical polynomial hashes. Both must keep their names.
    sample.write_text("task main() -> i64 { bind Aa = 1; bind BB = true; "
                      "when BB { give Aa; } give 0; }")
    check(sample)
    sample.write_text("task main() -> i64 { bind b = heap(1); free(b); give b[0]; }")
    assert check(sample, "--mir", status=1)[1].startswith("4")
    check(sample, "--mir", "--symbols", status=2)
    rows = check(root/"examples/result.larp", "--mir")
    assert rows[0] == "LPMIR1" and len(rows) == 2 + int(rows[1]) * 7
    ops = rows[2::7]
    assert ops.count("release") == 2
    assert "unpack pack release return label unpack" in " ".join(ops)
    assert check(root/"bootstrap/check.larp", "--mir")[0] == "LPMIR1"
    for folder in ("examples", "std", "bootstrap"):
        for path in (root/folder).rglob("*.lar*"):
            if path.suffix in (".lar", ".larp"):
                assert int(check(path, "--lib")[0]) > 0, path
