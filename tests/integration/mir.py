"""Validate graph-local LPMIR1 and execute a small subset against native output."""
from collections import namedtuple
from pathlib import Path
import operator
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()
Inst = namedtuple("Inst", "op node ty x y z next")


def lower(path, *args):
    lines = sp.check_output([checker, path, "--mir", "--std", root/"std", *args],
                            cwd=work, text=True, timeout=60).splitlines()
    assert lines[0] == "LPMIR1" and len(lines) == 2 + int(lines[1]) * 7
    code = [None]
    for j in range(2, len(lines), 7):
        code.append(Inst(lines[j], *map(int, lines[j+1:j+7])))
    verify(code, path)
    return code


def verify(code, path):
    symbols = {r.x for r in code[1:] if r.op in ("task", "extern", "export")}
    start = 0
    for pc, r in enumerate(code[1:], 1):
        op, node, ty, x, y, z, link = r
        where = path, pc, r
        assert node > 0 and (ty > 0 or op in ("jump", "branch", "label", "end")), where
        if op in ("task", "extern", "export", "const.begin"):
            assert not start, where
            start, labels, targets, closed = pc, set(), set(), False
        assert start, where
        if link:
            assert pc < link < len(code), where
        if op in ("end", "const.end"):
            assert x == code[start].x and targets <= labels, where
            assert closed or code[start].op in ("extern", "const.begin"), where
            start = 0
            continue
        if op == "label":
            assert closed and x not in labels, where
            labels.add(x)
            closed = False
            continue
        assert not closed, where
        if op == "branch":
            targets.update((y, z))
            assert code[x].ty == 2, where
        if op == "jump":
            targets.add(x)
        if op in ("call", "function"):
            assert x in symbols, where
        if op == "return":
            assert ty == code[start].ty == code[x].ty, where
        closed = op in ("branch", "jump", "return")
        refs = []
        if op in ("branch", "return", "show", "unary", "unpack", "case.tag",
                  "field", "field.ptr", "indirect.ptr", "deref", "materialize", "slice"):
            refs.append(x)
        if op in ("binary", "index.ptr", "store", "scalar"):
            refs.extend((x, y))
        if op in ("init", "array", "heap", "alloc", "arena", "edit", "borrow"):
            refs.append(y)
        if op == "call":
            while y:
                refs.append(y)
                y = code[y].next
        assert all(start < value < pc for value in refs), where
    assert not start, path


def execute(code):
    # For the fixtures below main is the final task. Track live allocations
    # independently of slots to catch double release and missing cleanup.
    tasks = {r.x: i for i, r in enumerate(code) if r and r.op == "task"}
    labels = {r.x: i for i, r in enumerate(code) if r and r.op == "label"}
    live, output = set(), []
    binary = {43: operator.add, 45: operator.sub, 42: operator.mul,
              60: operator.lt, 262: operator.eq}

    def call(fn, args):
        slots, values = {}, {0: None}
        pc = tasks[fn] + 1
        for _ in range(10000):
            op, _, _, x, y, z, _ = code[pc]
            if op == "param":
                slots[x] = next(args)
            elif op == "imm":
                values[pc] = x
            elif op == "init":
                slots[x] = values[y]
            elif op == "slot":
                values[pc] = (slots, x)
            elif op == "load":
                values[pc] = slots[x]
            elif op == "store":
                base, index = values[x]
                base[index] = values[y]
            elif op == "binary":
                values[pc] = binary[z](values[x], values[y])
            elif op == "branch":
                pc = labels[y if values[x] else z]
            elif op == "jump":
                pc = labels[x]
            elif op == "call":
                params = []
                while y:
                    params.append(values[y])
                    y = code[y].next
                values[pc] = call(x, iter(params))
            elif op == "pack":
                values[pc] = (y, values[x])
            elif op == "case.tag":
                values[pc] = values[x][0]
            elif op == "unpack":
                assert values[x][0] == y
                values[pc] = values[x][1]
            elif op in ("heap", "arena"):
                values[pc] = [0] * values[y]
                live.add(id(values[pc]))
            elif op == "index.ptr":
                assert id(values[x]) in live
                values[pc] = (values[x], values[y])
            elif op == "deref":
                base, index = values[x]
                values[pc] = base[index]
            elif op == "clear":
                slots[x] = None
            elif op == "release":
                if slots[x] is not None:
                    live.remove(id(slots[x]))
            elif op == "show":
                output.append(str(values[x]))
            elif op == "return":
                return values[x]
            else:
                raise AssertionError(code[pc])
            pc += 1
        raise AssertionError("MIR did not terminate")

    assert call(next(reversed(tasks)), iter(())) == 0
    assert not live
    return output


with tempfile.TemporaryDirectory(dir=".") as d:
    work = Path(d).resolve()
    checker = work / ("check.exe" if sys.platform == "win32" else "check")
    sp.run([larc, "build", root/"bootstrap/check.larp", "-O2"],
           cwd=work, check=True, timeout=300)
    for folder in ("examples", "std", "bootstrap"):
        for path in sorted((root/folder).rglob("*.lar*")):
            if path.suffix in (".lar", ".larp"):
                rows = lower(path, "--lib")
                if path == root/"examples/text.larp":
                    assert any(r.op == "scalar" and rows[r.x].ty == 3 for r in rows[1:])
                if path == root/"examples/ffi.larp":
                    assert any(r.op == "extern" and r.y == 291 for r in rows[1:])
                if path == root/"examples/generics.larp":
                    assert any(r.op == "call" and r.z for r in rows[1:])
    sample = work/"main.larp"
    sample.write_text(r'''
const S = Prefix + "🌍\n";
const Prefix = "Я";
const Eq = S == "Я🌍\n";
const Ne = "ab" != "ba";
const Bound = 9223372036854775807 + 1;
task main() -> i64 {
    const Local = !(Bound >= 0);
    const N = len(S);
    const B = bytes(S);
    show N;
    show B;
    show Eq;
    show Ne;
    show Local;
    show Bound;
    give 0;
}
''', encoding="utf8")
    rows = lower(sample)
    assert not any(r.op in ("binary", "unary", "const.ref", "const.begin", "init")
                   for r in rows[1:])
    assert [rows[r.x].x for r in rows[1:] if r.op == "show"] == [3, 7, 1, 1, 1, -(2**63)]
    sample.write_text("""
task same[T](x: T) -> T { give x; }
task relay[T](x: T) -> T { give same[T](x); }
task unused[T](x: T) -> T { give x; }
task main() -> i64 {
    show relay[i64](42);
    show relay[bool](true);
    show same[i64](1);
    give 0;
}
""", encoding="utf8")
    rows = lower(sample)
    specs = [r for r in rows[1:] if r.op == "task" and r.z]
    assert len(specs) == 4 and len({r.x for r in specs}) == 4
    assert sorted(r.ty for r in specs) == [1, 1, 2, 2]
    targets = {r.x: r.z for r in specs}
    assert all(targets[r.x] == r.z for r in rows[1:] if r.op == "call")
    sample.write_text("""
choice Event { Empty; Data(i64); }
task pick(n: i64) -> Result[i64, i64] {
    when n == 1 { give Err(17); }
    give Ok(n + 5);
}
task fetch(n: i64) -> Result[Event, i64] {
    bind a = heap(1);
    bind b = heap(1);
    bind k = pick(n)?;
    free(b);
    give Ok(Event.Data(k));
}
task sub(a: i64, b: i64) -> i64 { give a - b; }
task main() -> i64 {
    vary i = 0;
    cycle i < 3 {
        match fetch(i) {
            Err(code) { show code; }
            Ok(event) {
                match event {
                    Data(n) { show sub(n, sub(4, 2)); }
                    Empty { give 1; }
                }
            }
        }
        i <- i + 1;
    }
    give 0;
}
""", encoding="utf8")
    for path in (sample, root/"examples/branches.larp"):
        code = lower(path)
        assert code == lower(path)
        native = sp.check_output([larc, "run", path], cwd=work, text=True, timeout=120)
        assert execute(code) == native.splitlines(), path
        if path == sample:
            releases = [r.x for r in code[1:] if r.op == "release"]
            assert releases[:2] == releases[-2:] and releases[0] > releases[1]
