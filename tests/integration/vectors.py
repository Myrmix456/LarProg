"""Compare scalar seed and SIMD backend on unaligned slices and tails."""
from pathlib import Path
import platform
import re
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
source = """use std.simd;
task sum4(xs: []i64) -> i64 { give 123; }
task main() -> i64 {
    vary a = heap(4104);
    vary cases = read();
    cycle cases > 0 {
        bind n = read();
        bind start = read();
        bind step = read();
        bind m = read();
        bind delta = read();
        a[0] <- 99;
        a[n + 1] <- 77;
        bind size = simd::fill_cycle(edit(a[1:n + 1]), start, step, m);
        show size;
        when size >= 0 {
            show simd::add_scalar(edit(a[1:n + 1]), delta);
            show simd::sum(a[1:n + 1]);
            match simd::dot(a[1:n + 1], a[:n]) {
                Ok(product) { show product; }
                Err(msg) { give 1; }
            }
            vary j = 0;
            cycle j < n + 2 { show a[j]; j <- j + 1; }
        }
        cases <- cases - 1;
    }
    match simd::dot(a[:2], a[:1]) {
        Ok(product) { give 1; }
        Err(msg) { show len(msg); }
    }
    show sum4(a[:]);
    give 0;
}
"""

def signed(n):
    return (n + 2**63) % 2**64 - 2**63

lengths = [*range(34), *range(60, 85), 127, 128, 129, 4099]
cases = [(n, a, b, m, d) for n in lengths for a, b, m, d in (
    (31, 7919, 65521, -100), (1, 0, 1, 5), (2**63 - 1, 2**62, 2147483647, 2**63 - 1),
    (2147483646, 2147483646, 2147483647, -17))]
cases += [(7, -1, 1, 2, 0), (4, 1, -3, 5, 0), (9, 1, 1, 0, 0), (8, 1, 1, 2**31, 0)]
payload = str(len(cases)) + "\n"
expected = []
for n, a, b, m, d in cases:
    payload += f"{n}\n{a}\n{b}\n{m}\n{d}\n"
    if not 0 < m < 2**31 or min(a, b) < 0:
        expected.append(-1)
        continue
    data = [signed((a + i * b) % m + d) for i in range(n)]
    dot = signed(sum(x * y for x, y in zip(data, [99, *data])))
    expected.extend([n, n, signed(sum(data)), dot, 99, *data, 77])
expected.append(len("dot: length mismatch"))
expected.append(123)

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    (work / "lanes.larp").write_text(source)
    for opts in (["--compiler=c", "-O3"], ["-O0"], ["-O3", "--emit-ir", "--emit-asm"]):
        sp.run([larc, "build", "lanes.larp", *opts], cwd=work, check=True, timeout=120)
        exe = work / ("lanes.exe" if sys.platform == "win32" else "lanes")
        out = sp.check_output([exe], cwd=work, text=True, input=payload, timeout=20)
        assert list(map(int, out.split())) == expected, opts
    ir = (work / "lanes.ll").read_text()
    assert "add <4 x i64>" in ir and "add <4 x i32>" in ir
    assert ir.count("bulk:") >= 2 and "%part3.next" in ir
    assert ".prod3.mul = mul i64" in ir
    asm = (work / "lanes.s").read_text()
    if platform.machine().lower() in ("aarch64", "arm64"):
        assert re.search(r"\badd\s+v\d+\.2d\b", asm) and re.search(r"\badd\s+v\d+\.4s\b", asm)
    else:
        assert re.search(r"\bv?paddq\b", asm) and re.search(r"\bv?paddd\b", asm)

    (work / "stride.larp").write_text("""use std.collections as seq;
task main() -> i64 {
    vary n = read();
    cycle n > 0 {
        bind length = read();
        bind delta = read();
        bind path = seq::stride(length, delta);
        vary pos = 0;
        vary j = 0;
        cycle j < 20 {
            pos <- seq::advance(path, pos);
            show pos;
            j <- j + 1;
        }
        n <- n - 1;
    }
    give 0;
}""")
    pairs = [(size, delta) for size in (0, 1, 8, 33, 2**63 - 1)
             for delta in (-2**63, -17, 0, 3, 7919, 2**63 - 2)]
    data = f"{len(pairs)}\n" + "".join(f"{n}\n{d}\n" for n, d in pairs)
    out = sp.check_output([larc, "run", "stride.larp", "-O3"], cwd=work, text=True,
                          input=data, timeout=120)
    assert list(map(int, out.split())) == [
        i * d % n if n else 0 for n, d in pairs for i in range(1, 21)]
