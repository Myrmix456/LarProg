"""Verify exclusive arguments and transitive loan lifetimes across modules."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

driver = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "main.larp"
    (work / "writer.larp").write_text("""
pub task change(a: mut []i64) -> i64 { a[0] <- 5; give a[0]; }
pub task put[T](a: mut []T, x: T) -> i64 { a[0] <- x; give 7; }
pub task both(a: []i64, b: mut []i64) -> i64 { b[0] <- 1; give a[0]; }
""")
    head = """use writer;
task main() -> i64 {
    vary xs = heap(4);
    xs[0] <- 42;
    bind m = edit(xs);
"""

    def check(body, code=None, output=None, opt="-O0"):
        src.write_text(head + body + "give 0; }")
        command = ["check", src] if output is None else ["run", src, opt]
        p = sp.run([driver, *command], cwd=work, text=True, capture_output=True, timeout=90)
        if code:
            assert p.returncode == 1 and code in p.stderr and "hint:" in p.stderr, (body, p)
        else:
            assert not p.returncode and not p.stderr, (body, p)
            if output is not None:
                assert p.stdout.splitlines() == output, p

    for action in ["show writer::change(m);", "show writer::put[i64](m, 4);",
                   "show writer::both(r, m);", "m[0] <- 2;"]:
        check("bind r = m[:];" + action + "show r[0];", "E407")
    check("bind r = m[:]; show len(m); show r[0]; show writer::change(m); free(xs);",
          output=["4", "42", "5"])
    check("bind r = m[:]; cycle true { show r[0]; show writer::change(m); }", "E407")
    check("when true { bind r = m[:]; show r[0]; } free(xs);", output=["42"])
    check("bind guard = m[:]; free(xs);", "E420")
    # Generate chains of read-only views. The owner must remain borrowed
    # through the final access, regardless of the number of intermediate views.
    for depth in (1, 2, 4, 8, 16, 32):
        links = "bind r0 = m[:];" + "".join(
            f"bind r{i+1} = r{i}[:];" for i in range(depth))
        use = f"show r{depth}[0];"
        check(links + "free(xs);" + use, "E420")
        check(links + use + "free(xs);")

    head = """task sum(a: []i64, n: i64) -> i64 { give a[0] + n; }
task sum_reverse(n: i64, a: []i64) -> i64 { give n + a[1]; }
task mutate(a: mut []i64, n: i64) -> i64 { a[0] <- n; give n; }
task pair(a: []i64, p: *[i64; 2]) -> i64 { give a[0]; }
task reverse_pair(p: *[i64; 2], a: []i64) -> i64 { give a[0]; }
task poke(p: *[i64; 2]) -> i64 {
    unsafe { *p <- [3, 4]; }
    give 1;
}
task main() -> i64 {
    vary a = [1, 2];
    bind p = &a;
    bind q = p;
"""
    check("bind edit = edit(a); bind copy = edit; show copy[0];", "E418")
    for expr in ["&a", "p", "q"]:
        check(f"bind r = a[:]; show poke({expr}); show r[0];", "E407")
        check(f"bind r = edit(a); show poke({expr}); show r[0];", "E420")
        check(f"show pair(a[:], {expr});", "E419")
        check(f"show reverse_pair({expr}, a[:]);", "E419")
    check("bind r = a[:]; unsafe { *q <- [3, 4]; } show r[0];", "E407")
    check("unsafe { show mutate(edit(a), (*q)[0]); }", "E419")
    check("show sum(a[:], poke(q));", "E419")
    for opt in ("-O0", "-O3"):
        check("unsafe { show sum(a[:], (*q)[1]); show sum_reverse((*q)[1], a[:]); }"
              "bind r = a[:]; show r[0]; show poke(q); show a[0]; show a[1];",
              output=["3", "4", "1", "1", "3", "4"], opt=opt)
