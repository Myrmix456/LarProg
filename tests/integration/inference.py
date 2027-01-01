"""Native generic argument inference must survive concrete rechecking and MIR."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

driver = Path(sys.argv[1]).resolve()
defs = """
record Box[T] { item: T; }
trait Named { task label() -> text; }
record Point { value: i64; }
task label(p: Point) -> text { give "point"; }
task name[T: Named](p: T) -> text { give p.label(); }
task same[T](a: T, b: T) -> T { give a; }
task unwrap[T](b: Box[T]) -> T { give b.item; }
task flip[A,B](x: A, y: B) -> B { give unwrap(Box(y)); }
task call[A,B](f: Closure[B,A], x: A) -> B { give f(x); }
task first[T](xs: []T) -> T { give xs[0]; }
task later[T](x: T) -> i64 { show x; give 0; }
task opaque[T](p: *void, x: T) -> T { give x; }
task unknown[T](x: i64) -> i64 { give x; }
task bad[T](x: T) -> i64 { give x; }
"""
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "infer.larp"
    src.write_text(defs + """
task main() -> i64 {
    defer later("done");
    vary n = 0;
    unsafe { show opaque(&n, 1); show opaque[i64](&n, 1); }
    show name(Point(1));
    show flip(0, "text");
    show flip("text", 7);
    show call(task(x: i64) -> text { give "ok"; }, 10);
    bind xs = [Box(12), Box(13)];
    show unwrap(first(xs[:]));
    show same[i64](9, 8);
    show unknown[bool](3);
    give 0;
}
""")
    for opt in ("-O0", "-O3"):
        p = sp.run([driver, "run", src, opt], cwd=work, text=True, capture_output=True, timeout=90)
        assert (p.returncode, p.stdout.splitlines(), p.stderr) == (
            0, ["1", "1", "point", "text", "7", "ok", "12", "9", "3", "done"], ""), p
    for body, code in [
        ('show bad(true);', 301),
        ('show same(1, "x");', 437),
        ('show unknown(1);', 437),
        ('show name(1);', 426),
        ('show flip[i64](1, 2);', 343),
        ('bind a = [1]; bind b = Box(a[:]);', 405),
        ('show call(task(x: i64) -> text { give "ok"; }, true);', 437),
    ]:
        src.write_text(defs + "task main() -> i64 { " + body + " give 0; }")
        p = sp.run([driver, "check", src], cwd=work, capture_output=True, text=True, timeout=30)
        assert p.returncode == 1 and f"E{code}" in p.stderr, (body, p)

    # Twelve concrete bodies exceed both initial MIR capacities. Deliberate
    # collisions share the first and last eight characters of every name.
    names = [f"TestType{i:02}LongName" for i in range(12)]
    src.write_text("task sum[T](x:T)->i64 { vary a=0;" + "a <- a + 1;" * 40 + "give a;}" +
                   "".join(f"record {name} {{ x:i64; }}" for name in names) +
                   "task main()->i64 {" + "".join(f"show sum({name}(1));" for name in names) +
                   "give 0;}")
    p = sp.run([driver, "run", src, "-O0"], cwd=work, text=True, capture_output=True, timeout=90)
    assert (p.returncode, p.stdout.splitlines(), p.stderr) == (0, ["40"] * len(names), ""), p
