"""Anonymous tasks, partial application, lifetimes and specialization."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()

source = r'''
use std.dynamic;
use std.vec;
record Pair { bump: Closure; read_now: Closure[i64]; }
record Factor { scale: f64; }

task counter(start: i64) -> Pair {
    vary state = start;
    bind bump = task(delta: i64) -> i64 {
        state <- state + delta;
        give state;
    };
    bind read_now = task() -> i64 { give state; };
    state <- state + 1;
    give Pair(bump, read_now);
}
task nested(prefix: text) -> Closure[Closure[text, text], text] {
    bind separator = " / ";
    give task(middle: text) -> Closure[text, text] {
        give task(last: text) -> text {
            give prefix + separator + middle + separator + last;
        };
    };
}
task retain[T](value: T) -> Closure[T] {
    give task() -> T { give value; };
}
task previous[T](start: T) -> Closure[T, T] {
    vary current = start;
    give task(next: T) -> T {
        bind old = current;
        current <- next;
        give old;
    };
}
task sum(a: i64, b: i64) -> i64 { give a + b; }
task compute(prefix: text, bias: f64, x: f64, y: f64) -> f64 {
    show prefix;
    give bias + x * y;
}
task invoke_twice(fn: Closure, n: i64) -> i64 { give fn(fn(n)); }
task vector() -> Result[i64, text] {
    bind zero = task() -> i64 { give -1; };
    vary callbacks = heap[vec::Vec[Closure[i64]]](1, vec::empty[Closure[i64]](zero));
    vary i = 0;
    cycle i < 32 {
        vary x = i;
        bind f = task() -> i64 { x <- x + 1; give x; };
        bind n = dynamic::push[Closure[i64]](grow(callbacks), f)?;
        i <- i + 1;
    }
    bind first = vec::get[Closure[i64]](callbacks[:], 0)?;
    bind last = vec::get[Closure[i64]](callbacks[:], 31)?;
    give Ok(first() + first() + last());
}
task extend() -> Closure[text, text] {
    vary text_state = "";
    give task(piece: text) -> text {
        text_state <- text_state + piece;
        give text_state;
    };
}
task decorated(fn: Closure[text, text], item: text) -> i64 {
    bind updated = fn(":" + item);
    give len(updated);
}
task main() -> i64 {
    vary samples = [4, 8];
    bind bump_first = task() -> i64 {
        samples[0] <- samples[0] + 1;
        give samples[0];
    };
    when true {
        bind view = samples[:];
        when view[0] != 4 { give 2; }
    }
    when bump_first() != 5 { give 3; }
    when samples[0] != 5 { give 4; }
    bind color = previous[text]("red");
    bind fraction = previous[f64](1.25);
    when color("gr" + "een") != "red" { give 5; }
    when fraction(2.5) != 1.25 { give 6; }
    when color("blue") != "green" { give 7; }
    when fraction(3.75) != 2.5 { give 8; }
    bind a = counter(10);
    bind b = counter(0);
    bind bump = a.bump;
    bind read_now = a.read_now;
    bind other = b.read_now;
    show bump(4);
    show read_now();
    show other();
    bind both = nested("A" + "B");
    bind greeting = both("middle");
    show greeting("end");
    bind integer = retain[i64](42);
    bind string = retain[text]("captured");
    show integer();
    show string();
    bind coeff = Factor(2.5);
    bind intercept = 0.5;
    bind affine = task(x: f64, y: f64) -> f64 { give x * coeff.scale + y + intercept; };
    show affine(2.0, 3.0);
    bind bound = closure(compute, "mix", 1.5);
    show bound(2.0, 3.0);
    bind add = closure(sum);
    show add(2, 3);
    bind fixed = closure(sum, 6, 8);
    show fixed();
    bind amount = 5;
    show invoke_twice(task(v: i64) -> i64 { give v + amount; }, 7);
    bind transform = task(x: i64) -> i64 { give bump(x); };
    show transform(2);
    show a.read_now();
    show counter(9).bump(5);
    show nested("X")("Y")("Z");
    bind funcs = [bump, transform];
    show funcs[0](1);
    bind combine = extend();
    show decorated(combine, "a");
    show decorated(combine, "b");
    show combine("!");
    bind checked = task(x: i64) -> Result[i64, text] {
        when x < 0 { give Err("negative"); }
        give Ok(x + amount);
    };
    match checked(-1) { Err(msg) { show msg; } Ok(v) { give 2; } }
    match vector() { Ok(v) { show v; } Err(err) { show err; give 1; } }
    give 0;
}
'''

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "callbacks.larp"
    src.write_text(source, encoding="utf8")
    for opt in ("-O0", "-O3"):
        if opt == "-O3":
            formatted = sp.check_output([larc, "fmt", src], cwd=work, timeout=30)
            src.write_bytes(formatted)
            assert sp.check_output([larc, "fmt", src], cwd=work, timeout=30) == formatted
        p = sp.run([larc, "run", src, opt], cwd=work, text=True, capture_output=True, timeout=100)
        assert not p.returncode and p.stdout.splitlines() == [
            "15", "15", "1", "AB / middle / end", "42", "captured", "8.5",
            "mix", "7.5", "5", "14", "17", "17", "17", "15", "X / Y / Z", "18", "2", "4", ":a:b!", "negative", "35"], p

    for statement, error in [
        ("vary xs = heap(2); bind op = task() -> i64 { give xs[0]; };", 430),
        ("bind xs = [1]; bind view = xs[:]; bind op = task() -> i64 { give view[0]; };", 430),
        ("vary x = 1; unsafe { bind p = &x; bind op = task() -> i64 { unsafe { give *p; } }; }", 430),
        ("bind x = 2; bind op = task() -> i64 { x <- 3; give x; };", 403),
        ("bind op = task() -> i64 { show 0; };", 314),
        ("bind op = task() -> f64 { give 1; };", 301),
        ("bind op: Closure = task(a: text) -> i64 { give len(a); };", 301),
        ("bind op = task(a: f64) -> f64 { give a; }; show op(1);", 301),
        ("bind op = task() -> i64 { give 1; }; show op(1);", 308),
    ]:
        src.write_text("task main() -> i64 { " + statement + " give 0; }")
        p = sp.run([larc, "check", src], cwd=work, capture_output=True, text=True, timeout=30)
        assert p.returncode == 1 and f"E{error}" in p.stderr, (statement, p)

    loan = """
record Hooks { run: Closure[i64]; }
task invoke(xs: []i64, fn: Closure[i64]) -> i64 { give fn(); }
task combine(xs: []i64, value: i64) -> i64 { give xs[0] + value; }
task main() -> i64 {
    vary xs = [1, 2];
    bind f = task() -> i64 { xs[0] <- 9; give xs[0]; };
    BODY
    give 0;
}
"""
    for expr in [
        "bind view = xs[:]; show f();",
        "bind view = edit(xs); bind g = f; show g();",
        "bind view = xs[:]; bind h = Hooks(f); show h.run();",
        "bind view = edit(xs); bind callbacks = [f]; show callbacks[0]();",
        "show invoke(xs[:], f);",
        "show combine(xs[:], f());",
    ]:
        src.write_text(loan.replace("BODY", expr))
        p = sp.run([larc, "check", src], cwd=work, capture_output=True, text=True, timeout=30)
        assert p.returncode == 1 and "E431" in p.stderr, (expr, p)
