"""Stress specialization, imports, task groups and cache invalidation together."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

driver = Path(sys.argv[1]).resolve()
partitions = 16
width = 10
size = 259

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    (work / "kernel.larp").write_text("""
trait Batch { type Seed; start: Seed; transform: Closure[Seed, Seed]; }
pub task compute[T: Batch](job: T) -> i64 {
    vary values = heap(259);
    bind bias = job.transform(job.start);
    vary i = 0;
    cycle i < len(values) { values[i] <- (i ^ bias) & 1023; i <- i + 1; }
    vary total = 0;
    i <- 0;
    cycle i < len(values) { total <- total + values[i]; i <- i + 1; }
    give total;
}
""")

    def leaf(n, bias):
        (work / f"leaf{n}.larp").write_text(f"""
use kernel;
record Row{n} {{ start: i64; transform: Closure[i64, i64]; }}
pub task sum() -> i64 {{
    bind f = task(v: i64) -> i64 {{ give v + {bias}; }};
    give kernel::compute[Row{n}](Row{n}({n}, f));
}}
""")

    def combine(name, children):
        imports = "".join(f"use {child};\n" for child in children)
        expr = " + ".join(f"{child}::sum()" for child in children)
        (work / f"{name}.larp").write_text(imports + "pub task sum() -> i64 { give " + expr + "; }")

    for n in range(partitions * width):
        leaf(n, 1)
    for part in range(partitions):
        combine(f"part{part}", [f"leaf{part * width + i}" for i in range(width)])
    main = work / "main.larp"
    imports = "".join(f"use part{i};\n" for i in range(partitions))
    cases = "".join(f"when n == {i} {{ give part{i}::sum(); }}\n" for i in range(partitions))
    submit = "".join(f"bind f{i} = async::spawn_in(worker, {i}, group)?;\n" for i in range(partitions))
    collect = "".join(f"total <- total + async::await(f{i})?;\n" for i in reversed(range(partitions)))
    main.write_text(imports + "use std.async; task worker(n: i64) -> i64 {\n" + cases + """
    give -1;
}
task process(group: async::Group) -> Result[i64, text] {
    vary total = 0;
""" + submit + collect + """
    give Ok(total);
}
task run() -> Result[i64, text] {
    bind group = async::group()?;
    bind result = process(group);
    bind unused = async::finish(group)?;
    give result;
}
task main() -> i64 {
    match run() { Ok(v) { show v; give 0; } Err(msg) { show msg; give 1; } }
}
""")

    def verify(changed, hit):
        expected = sum((i ^ (n + (73 if changed and n == 87 else 1))) & 1023
                       for n in range(partitions * width) for i in range(size))
        p = sp.run([driver, "run", main, "-O2", "--incremental", "--profile"],
                   cwd=work, capture_output=True, text=True, timeout=160)
        assert p.returncode == 0 and p.stdout.strip() == str(expected), p
        for stage in ("frontend", "object"):
            assert stage + ("_cache_hit" if hit else "_cache_miss") in p.stderr, p

    verify(False, False)
    verify(False, True)
    leaf(87, 73)
    verify(True, False)
    (work / "leaf87.larp").write_text("pub task sum() -> i64 { give missing; }")
    p = sp.run([driver, "run", main, "-O2", "--incremental"], cwd=work,
               capture_output=True, text=True, timeout=60)
    assert p.returncode and not p.stdout and "leaf87.larp" in p.stderr, p

    # Each leaf defines thirteen functions and a distinct nominal type.
    # The first wave of calls fills only 160 slots. Nested generic calls
    # grow the queue to 2,080 keys. Repeated leaf calls must share code.
    depth = 13
    chain = ["pub task step0[T](x: T) -> i64 { give x.value; }"]
    for level in range(1, depth):
        args = "[T]" if level % 2 else ""
        chain.append(f"pub task step{level}[T](x: T) -> i64 {{ "
                     f"give step{level - 1}{args}(x) + {level}; }}")
    (work / "kernel.larp").write_text("\n".join(chain))
    for n in range(partitions * width):
        lines = ["use kernel;", "record Row { value: i64; }"]
        lines.append(f"task op0() -> i64 {{ give {n}; }}")
        for level in range(1, depth - 1):
            lines.append(f"task op{level}() -> i64 {{ give op{level - 1}() + 1; }}")
        call = f"kernel::step{depth - 1}"
        lines.append(f"pub task sum() -> i64 {{ bind r = Row(op{depth - 2}()); "
                     f"give {call}[Row](r) + {call}(r); }}")
        (work / f"leaf{n}.larp").write_text("\n".join(lines))
    expr = " + ".join(f"part{i}::sum()" for i in range(partitions))
    main.write_text(imports + "task main() -> i64 { show " + expr + "; give 0; }")
    p = sp.run([driver, "run", main, "-O0", "--emit-ir"], cwd=work,
               capture_output=True, text=True, timeout=160)
    expected = sum(2 * (n + depth - 2 + sum(range(depth))) for n in range(partitions * width))
    assert p.returncode == 0 and p.stdout.strip() == str(expected), p
    ir = main.with_suffix(".ll").read_text(encoding="utf8")
    functions = ir.count("define internal i64 @.f")
    assert functions == 2 * partitions * width * depth + partitions + 1, functions

    # A growing type argument is different from direct recursion. Ensure
    # the depth guard still fires with enough room in the MIR and type arenas.
    main.write_text("""
use kernel;
record Box[T] { value: T; }
task nested[T]() -> i64 { give nested[Box[T]](); }
task main() -> i64 { give nested[i64](); }
""")
    p = sp.run([driver, "check", main], cwd=work, capture_output=True, text=True, timeout=30)
    assert p.returncode == 1 and "E340" in p.stderr, p
