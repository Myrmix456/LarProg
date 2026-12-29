"""Differential checks for transparent changes of heap representation."""
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
program = """
task main() -> i64 {
    vary groups = read();
    cycle groups > 0 {
        bind n = read();
        vary data = heap(n);
        show len(data);
        vary ops = read();
        cycle ops > 0 {
            bind index = read();
            bind value = read();
            show data[index];
            data[index] <- value;
            show data[index];
            ops <- ops - 1;
        }
        vary i = 0;
        vary sum = 0;
        cycle i < n { sum <- sum + data[i]; i <- i + 1; }
        show sum;
        free(data);
        groups <- groups - 1;
    }
    give 0;
}
"""

fallback = """
task main() -> i64 {
    bind n = read();
    vary a = heap(n);
    vary b = heap[i64](n, 17);
    vary c = heap(n);
    vary d = heap(n);
    vary small = heap(10);
    a[11] <- 5;
    bind view = a[10:12];
    show view[1];
    show b[0];
    c[0] <- 6;
    bind moved = move(c);
    show moved[0];
    vary i = 0;
    cycle i < n { d[i] <- i + 1; i <- i + 1; }
    show d[n - 1];
    show small[9];
    give 0;
}
"""

rng = random.Random(8421)
lengths = [0, 1, 4095, 4096, 4097, 65537]
inputs, expected = [len(lengths)], []
for n in lengths:
    data = [0] * n
    edits = []
    if n:
        for _ in range(3):
            keys = list(range(min(n, 256)))
            rng.shuffle(keys)
            edits.extend((k, k + 1) for k in keys)
            edits.append((n - 1, -(2**63)))
            rng.shuffle(keys)
            edits.extend((k, 0) for k in keys)
        edits.extend((rng.randrange(n), rng.choice([0, -5, 2**63 - 1, 91])) for _ in range(700))
        if n == 65537:
            # Interleave tiles on both sides of the group boundary and
            # repeatedly cross both thresholds next to low occupancy tiles.
            for base in (0, 65280, 0):
                keys = list(range(base, base + 256))
                rng.shuffle(keys)
                for k in keys:
                    edits.extend([(k, -k - 1), (rng.randrange(256, 65280), 42)])
                rng.shuffle(keys)
                for k in keys:
                    edits.extend([(k, 0), (65536, k)])
                edits.extend((k, 0) for k in range(256, 65280, 64))
    inputs.extend([n, len(edits)])
    expected.append(n)
    for k, value in edits:
        inputs.extend([k, value])
        expected.extend([data[k], value])
        data[k] = value
    expected.append((sum(data) + 2**63) % 2**64 - 2**63)
payload = "".join(f"{n}\n" for n in inputs)

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()

    def build(stem, body, flags):
        src = work / (stem + ".larp")
        src.write_text(body, encoding="utf8")
        sp.run([larc, "build", src, "--emit-ir", *flags], cwd=work, check=True, timeout=120)
        return (work / (stem + ".exe" if sys.platform == "win32" else stem),
                src.with_suffix(".ll").read_text(encoding="utf8"))

    for i, flags in enumerate((["--compiler=c", "-O3"], ["-O0"], ["-O3"], ["-O3", "--no-vectorize"])):
        exe, ir = build(f"adaptive{i}", program, flags)
        if i:
            for name in ("new", "free", "set", "get"):
                assert any("call " in line and "@lp_flex_" + name in line for line in ir.splitlines())
            assert "load <4 x i64>" not in ir
        out = sp.check_output([exe], cwd=work, input=payload, text=True, timeout=30)
        assert list(map(int, out.split())) == expected, flags
        for index in (-1, 4096):
            p = sp.run([exe], input=f"1\n4096\n1\n{index}\n0\n", cwd=work,
                       capture_output=True, text=True, timeout=10)
            assert p.returncode == 2 and "index out of bounds" in p.stderr

    exe, ir = build("contiguous", fallback, ["-O3"])
    assert "call ptr @lp_flex_" not in ir
    assert "store <4 x i64>" in ir
    assert sp.check_output([exe], cwd=work, input="8192\n", text=True, timeout=10) == "5\n17\n6\n8192\n0\n"

    strided = """
task fill(n: i64, distance: i64) -> i64 {
    vary items = heap(n);
    vary p = 0;
    cycle p < n { items[p] <- p + 1; p <- p + distance; }
    vary total = 0;
    vary j = 0;
    cycle j < n { total <- total + items[j]; j <- j + 1; }
    give total;
}
task main() -> i64 {
    bind step = read();
    show fill(65537, step);
    give 0;
}
"""
    exe, ir = build("stride", strided, ["-O3"])
    assert "call ptr @lp_flex_strided" in ir
    for step in (1, 2, 3, 5, 256, 4096, 65537):
        answer = sp.check_output([exe], cwd=work, input=f"{step}\n", text=True, timeout=10)
        assert int(answer) == sum(range(1, 65538, step))
