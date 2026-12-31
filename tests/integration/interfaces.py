"""Structural task constraints and escaping, by-value closures."""
from pathlib import Path
import subprocess
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
source = """
use shapes;
record Point { x: i64; y: i64; }
task scaled(p: Point, factor: i64) -> i64 { give (p.x + p.y) * factor; }
task measure[T: shapes::Scalable](p: T) -> i64 { give p.scaled(3) + p.x; }
task twice[T: shapes::Scalable](p: T) -> i64 { give measure[T](p) * 2; }

task add(offset: i64, v: i64) -> i64 { give offset + v; }
task offset_by(n: i64) -> Closure { give closure(add, n); }
task repeat(f: Closure, n: i64) -> i64 { give f(f(n)); }
task main() -> i64 {
    show twice[Point](Point(2, 4));
    vary seed = 7;
    bind inc = closure(add, seed);
    seed <- 99;
    show inc(3);
    show repeat(offset_by(-2), 14);
    give 0;
}
"""
trait = "pub trait Scalable { x: i64; task scaled(i64) -> i64; }"

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    module = work / "shapes.larp"
    src = work / "traits.larp"
    module.write_text(trait, encoding="utf8")
    src.write_text(source, encoding="utf8")
    for opt in ("-O0", "-O3"):
        p = subprocess.run([larc, "run", src, opt], cwd=work, text=True,
                           capture_output=True, timeout=120)
        assert p.returncode == 0 and p.stdout.splitlines() == ["40", "10", "10"], p

    def reject(code, number):
        src.write_text(code, encoding="utf8")
        p = subprocess.run([larc, "check", src], cwd=work, text=True,
                           capture_output=True, timeout=30)
        assert p.returncode == 1 and f"E{number}" in p.stderr, (code, p)
        return p.stderr

    for requirement in ("x: text;", "missing: i64;", "task scaled() -> i64;",
                        "task scaled(i64) -> f64;", "task different(i64) -> i64;"):
        module.write_text("pub trait Scalable { " + requirement + " }", encoding="utf8")
        message = reject(source, 426)
        assert "Point requires Scalable" in message, message
        member = requirement.split("(")[0].split(":")[0].split()[-1]
        assert member in message.splitlines()[0], message
        if requirement == "x: text;":
            assert "field x expects text, found i64" in message, message
    module.write_text(trait, encoding="utf8")
    reject(source.replace("shapes::Scalable", "Point"), 425)
    reject(source.replace("closure(add, seed)", "closure(offset_by, seed, seed)"), 427)
    reject(source.replace("closure(add, seed)", "closure(add, true)"), 427)
    reject(source.replace("inc(3)", "inc(3.0)"), 301)
    reject(source.replace("inc(3)", "inc(1, 2)"), 308)
    reject("task main() -> i64 { vary xs = heap[Closure](2); give 0; }", 349)
    reject("record Data { op: Closure; } task main() -> i64 { "
           "vary a = arena[Data](2); vary xs = alloc(a, 2); give 0; }", 349)
