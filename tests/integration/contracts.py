"""Specialization, dynamic callbacks and non-text hash keys."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()

source = """
use std.keyed;
use requirements as req;
record Point { x: i64; }
trait Named { task label() -> text; }
trait Operation { task apply(i64) -> i64; }
record Action { apply: Closure[i64, i64]; }
task dispatch[T: Operation](action: T) -> i64 { give action.apply(6); }
task label(p: Point) -> text { give "point"; }
task value(p: Point) -> i64 { give p.x; }
task extract[T: req::Source + Named](p: T) -> i64 { give p.value(); }
task forward[V, T: req::Source[V]](p: T) -> V { give p.value(); }
task exercise() -> Result[i64, text] {
    bind hash = task(p: Point) -> i64 { give -1; };
    bind equal = task(a: Point, b: Point) -> bool { give a.x == b.x; };
    bind ops = keyed::Ops[Point](hash, equal);
    vary map = heap[keyed::Entry[Point, i64]](1, keyed::empty[Point, i64](Point(0), 0));
    vary i = 0;
    cycle i < 120 {
        bind n = keyed::put[Point, i64](grow(map), ops, Point(i), i * 2)?;
        i <- i + 1;
    }
    when !keyed::remove[Point, i64](edit(map), ops, Point(5)) { give Err("remove"); }
    match keyed::get[Point, i64](map[:], ops, Point(5)) {
        Ok(v) { give Err("tombstone"); }
        Err(msg) {}
    }
    bind replaced = keyed::put[Point, i64](grow(map), ops, Point(21), 77)?;
    when replaced != 119 { give Err("duplicate"); }
    show keyed::get[Point, i64](map[:], ops, Point(21))?;
    give keyed::get[Point, i64](map[:], ops, Point(119));
}
task main() -> i64 {
    bind h1 = Action(task(x: i64) -> i64 { give x * 7; });
    bind h2 = Action(task(x: i64) -> i64 { give x + 7; });
    bind handlers = [h1, h2];
    vary index = 0;
    cycle index < 2 { show dispatch[Action](handlers[index]); index <- index + 1; }
    show extract[Point](Point(42));
    show forward[i64, Point](Point(17));
    bind sum = task(a:i64,b:i64,c:i64,d:i64,e:i64,f:i64,g:i64,h:i64) -> i64 {
        give a + b + c + d + e + f + g + h;
    };
    show sum(1,2,3,4,5,6,7,8);
    match exercise() { Ok(v) { show v; give 0; } Err(msg) { show msg; give 1; } }
}
"""

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "contracts.larp"
    (work / "requirements.larp").write_text("pub trait Source { type Item; x: Item; task value() -> Item; }")
    src.write_text(source)
    for opt in ("-O0", "-O3"):
        p = sp.run([larc, "run", src, opt], cwd=work, text=True, capture_output=True, timeout=90)
        assert not p.returncode and p.stdout.splitlines() == ["42", "13", "42", "17", "36", "77", "238"], p
    for bad in (source.replace("Source +", "Source[text] +"), source.replace("Source +", "Source[i64, text] +"),
                source.replace("task apply(i64)", "task apply(text)"),
                source.replace("task label() -> text", "task label() -> i64")):
        src.write_text(bad)
        p = sp.run([larc, "check", src], cwd=work, text=True, capture_output=True, timeout=30)
        assert p.returncode == 1 and "E426" in p.stderr, p

    # Distinct specializations and bounds must not share inferred slots.
    inferred = """
record Box[T] { data: T; }
record Mapper[T, U] { from: Box[T]; convert: Closure[U, T]; to: U; }
trait Mapping { type Input; type Output; from: Box[Input]; task convert(Input) -> Output; to: Output; }
trait Target { type Value; to: Value; }
task accept[M: Mapping + Target](m: M) -> i64 { give 42; }
task main() -> i64 {
    bind a = Mapper[i64, text](Box[i64](1), task(x: i64) -> text { give "ok"; }, "end");
    bind b = Mapper[text, i64](Box[text]("a"), task(x: text) -> i64 { give len(x); }, 3);
    show accept[Mapper[i64, text]](a);
    show accept[Mapper[text, i64]](b);
    give 0;
}
"""
    for bound in ("Mapping + Target", "Target + Mapping"):
        src.write_text(inferred.replace("Mapping + Target", bound))
        p = sp.run([larc, "run", src, "-O2"], cwd=work, text=True, capture_output=True, timeout=90)
        assert not p.returncode and p.stdout.splitlines() == ["42", "42"], p
    for old, new, detail in [
        ("convert(Input)", "convert(Output)", "return type mismatch"),
        ("to: Output", "to: Input", "field to"),
        ("Box[Input]", "Box[text]", "field from"),
        ("type Output;", "type Output; type Unused;", "cannot infer associated type Unused"),
        ("Mapping +", "Mapping[i64] +", "wrong number"),
    ]:
        src.write_text(inferred.replace(old, new))
        p = sp.run([larc, "check", src], cwd=work, text=True, capture_output=True, timeout=30)
        assert p.returncode == 1 and "E426" in p.stderr and detail in p.stderr, (old, p)
