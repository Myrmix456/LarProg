"""Ordinary loops must vectorize by shape, independently of names and std.simd."""
from pathlib import Path
import platform
import re
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
source = """
task adjust(dst: mut []i64, src: []i64, k: i64, from: i64, end: i64) -> i64 {
    vary j = from;
    cycle j < end {
        dst[j] <- src[j] * 5 + k - j;
        j <- j + 1;
    }
    give j;
}
task combine(data: []i64, initial: i64) -> i64 {
    vary result = initial;
    vary p = 0;
    cycle p < len(data) {
        result <- result + (data[p] + initial - 17) * 3;
        p <- p + 1;
    }
    give result;
}
task main() -> i64 {
    vary a = heap(36);
    vary b = heap(36);
    vary fixed = [1,2,3,4,5,6,7];
    vary i = 0;
    cycle i < len(fixed) {
        fixed[i] <- fixed[i] + 11;
        i <- i + 1;
    }
    show combine(fixed[:], 4);
    vary cases = read();
    cycle cases > 0 {
        bind begin = read();
        bind end = read();
        bind k = read();
        i <- 0;
        cycle i < len(a) { a[i] <- i * 7; i <- i + 1; }
        i <- 0;
        cycle i < 36 { b[i] <- 42; i <- i + 1; }
        show adjust(edit(b[1:35]), a[1:35], k, begin, end);
        show combine(b[:], k);
        i <- 0;
        cycle i < 36 { show b[i]; i <- i + 1; }
        cases <- cases - 1;
    }
    give 0;
}
"""

def signed(n):
    return (n + 2**63) % 2**64 - 2**63

cases = [(i, n, k) for n in range(35) for i in (0, 1, 4)
         for k in (-19, 2**63 - 1, -2**63)]
payload = f"{len(cases)}\n"
expected = [4 + 3 * sum(v + 4 - 17 for v in range(12, 19))]
for start, stop, k in cases:
    payload += f"{start}\n{stop}\n{k}\n"
    values = [42] * 36
    for j in range(start, stop):
        values[1 + j] = signed((1 + j) * 35 + k - j)
    expected.extend([max(start, stop), signed(k + 3 * sum(x + k - 17 for x in values)), *values])

with tempfile.TemporaryDirectory(dir=".") as scratch:
    root = Path(scratch).resolve()
    builds = iter(range(1000))

    def build(program, *flags):
        global work, exe
        # Windows can keep a previously executed image open briefly.
        work = root / str(next(builds))
        work.mkdir()
        exe = work / ("plain.exe" if sys.platform == "win32" else "plain")
        (work / "plain.larp").write_text(program, encoding="utf8")
        sp.run([larc, "build", "plain.larp", "--emit-ir", *flags],
               cwd=work, check=True, timeout=120)
        return (work / "plain.ll").read_text(encoding="utf8")

    for flags in (["--compiler=c", "-O3"], ["-O0"], ["--no-vectorize", "-O3"],
                  ["-O2"], ["-O3", "--emit-asm"]):
        ir = build(source, *flags)
        if "--compiler=c" not in flags:
            assert "align 64\n{" in ir
        out = sp.check_output([exe], cwd=work, input=payload, text=True, timeout=20)
        assert list(map(int, out.split())) == expected, flags
        if flags[0] in ("-O2", "-O3"):
            # The fixed seven-element update is below the two-vector cutoff.
            assert len(re.findall(r"^av\d+\.body:", ir, re.M)) == 4
            assert sorted(re.findall(r"\.enough = icmp uge i64 %av\d+\.count, (\d+)", ir)) == ["12", "12", "8", "8"]
            assert "call i64 @llvm.vector.reduce.add" in ir and ".apart =" in ir
            assert ".post.scaled = mul i64" in ir and ".indices = phi <4 x i64>" in ir
        else:
            assert not re.search(r"^av\d+\.body:", ir, re.M)
    arm = platform.machine().lower() in ("aarch64", "arm64")
    pattern = r"\badd\s+v\d+\.2d\b" if arm else r"\bv?paddq\b"
    assert re.search(pattern, (work / "plain.s").read_text())

    for start, stop in ((-1, 8), (0, 35)):
        proc = sp.run([exe], cwd=work, input=f"1\n{start}\n{stop}\n1\n",
                      text=True, capture_output=True, timeout=10)
        assert proc.returncode == 2 and "index out of bounds" in proc.stderr

    # Nonzero starts, overflow, the bulk cutoff and every possible tail.
    long_sum = """
task main() -> i64 {
    vary a = heap(4110);
    vary i = 0;
    cycle i < len(a) { a[i] <- i * 19; i <- i + 1; }
    vary n = read();
    cycle n > 0 {
        vary sum = 17;
        i <- 3;
        cycle i < n {
            sum <- sum + (a[i] + 9223372036854775807) * 5;
            i <- i + 1;
        }
        show sum;
        show i;
        n <- read();
    }
    give 0;
}
"""
    lengths = [*range(1, 100), 129, 255, 4099]
    stream = "".join(f"{n}\n" for n in lengths) + "0\n"
    totals = []
    for n in lengths:
        totals.extend([signed(17 + sum((j * 19 + 2**63 - 1) * 5 for j in range(3, n))), max(3, n)])
    for flags in (["--compiler=c", "-O3"], ["-O3"]):
        ir = build(long_sum, *flags)
        assert (".bulk:" in ir) == (len(flags) == 1)
        out = sp.check_output([exe], cwd=work, text=True, input=stream, timeout=10)
        assert list(map(int, out.split())) == totals

    pairs = """
task main() -> i64 {
    vary a = heap(260);
    vary b = heap(260);
    vary dst = heap(260);
    vary n = read();
    cycle n > 0 {
        vary i = 0;
        cycle i < 260 {
            a[i] <- i * 9223372036854775807;
            b[i] <- 5 - i * 3;
            dst[i] <- 71;
            i <- i + 1;
        }
        i <- 3;
        cycle i < n { dst[i] <- a[i] - b[i]; i <- i + 1; }
        i <- 3;
        cycle i < n { a[i] <- a[i] + b[i]; i <- i + 1; }
        i <- 3;
        vary total = 31;
        cycle i < n { total <- total + (dst[i] * a[i] - 5) * 7; i <- i + 1; }
        show total;
        i <- 3;
        cycle i < n { b[i] <- dst[i] * a[i]; i <- i + 1; }
        i <- 0;
        cycle i <= n { show dst[i]; show a[i]; show b[i]; i <- i + 1; }
        n <- read();
    }
    give 0;
}
"""
    lengths = [1, 3, 19, *range(64, 86), 257]
    stream = "".join(f"{n}\n" for n in lengths) + "0\n"
    expected_pairs = []
    for n in lengths:
        total, data = 31, []
        for i in range(n + 1):
            x, y = signed(i * (2**63 - 1)), 5 - i * 3
            z = 71
            if 3 <= i < n:
                z, x = signed(x - y), signed(x + y)
                total += (z * x - 5) * 7
                y = signed(z * x)
            data.extend([z, x, y])
        expected_pairs.extend([signed(total), *data])
    for flags in (["--compiler=c", "-O3"], ["--no-vectorize", "-O3"], ["-O2"], ["-O3"]):
        ir = build(pairs, *flags)
        assert ir.count(".part3.pair =") == (2 if len(flags) == 1 else 0)
        assert ir.count(".prod3.mul =") == (2 if len(flags) == 1 else 0)
        out = sp.check_output([exe], cwd=work, text=True, input=stream, timeout=10)
        assert list(map(int, out.split())) == expected_pairs, flags

    # Literal bounds, fixed storage, two potentially overlapping sources.
    limits = """
task add(out: mut []i64, a: []i64, b: []i64) -> i64 {
    vary i = 0;
    cycle i < len(out) { out[i] <- a[i] + b[i]; i <- i + 1; }
    give i;
}
task main() -> i64 {
    vary a = heap(8);
    vary b = [1,2,3,4,5,6,7];
    vary i = 0;
    cycle i < 7 { a[i] <- i; i <- i + 1; }
    i <- 0;
    cycle i < 8 { a[i] <- a[i] + 1; i <- i + 1; }
    i <- 0;
    cycle i < len(a) { a[i] <- b[i]; i <- i + 1; }
    give 0;
}
"""
    ir = build(limits, "-O3")
    assert sorted(re.findall(r"\.enough = icmp uge i64 %av\d+\.count, (\d+)", ir)) == ["16", "8"]
    fault = sp.run([exe], cwd=work, text=True, capture_output=True, timeout=10)
    assert fault.returncode == 2 and "index out of bounds" in fault.stderr

    # Dependence, a loop-carried scalar, trapping arithmetic and a nonunit step.
    unsafe_loops = """
task main() -> i64 {
    vary a = [1,2,3,4,5,6,7,8,9];
    vary i = 1;
    cycle i < 9 { a[i] <- a[i - 1] + 2; i <- i + 1; }
    vary x = 1;
    i <- 0;
    cycle i < 9 { x <- x * 2 + a[i]; i <- i + 1; }
    i <- 0;
    cycle i < 9 { a[i] <- a[i] / 2; i <- i + 1; }
    i <- 0;
    cycle i < 9 { a[i] <- i; i <- i + 2; }
    show x;
    give 0;
}
"""
    assert not re.search(r"^av\d+\.body:", build(unsafe_loops, "-O3"), re.M)
    x = 1
    for j in range(9):
        x = x * 2 + 1 + j * 2
    assert int(sp.check_output([exe], cwd=work, timeout=10)) == x

    ramps = """
task main() -> i64 {
    vary a = heap(40);
    vary count = read();
    cycle count > 0 {
        bind seed = read();
        vary i = read();
        bind n = read();
        bind start = i;
        cycle i < n { a[i] <- (seed + i) % 37; i <- i + 1; }
        show i;
        i <- start;
        cycle i < n { show a[i]; i <- i + 1; }
        count <- count - 1;
    }
    give 0;
}
"""
    cases = [(seed, start, n) for seed in (-2**63, -7, 0, 37, 39, 61, 2**63-5)
             for start in (0, 3) for n in (0, 7, 8, 15, 16, 33, 37, 40)]
    payload = f"{len(cases)}\n"
    expected = []
    for seed, start, n in cases:
        payload += f"{seed}\n{start}\n{n}\n"
        expected.append(max(start, n))
        for i in range(start, n):
            x = signed(seed + i)
            expected.append(x % 37 if x >= 0 else -(-x % 37))
    for flags in (["-O3"], ["--no-vectorize", "-O3"]):
        ir = build(ramps, *flags)
        assert (".ramp = and i1" in ir) == (len(flags) == 1)
        out = sp.check_output([exe], cwd=work, input=payload, text=True, timeout=20)
        assert list(map(int, out.split())) == expected

    sweeps = """
task main() -> i64 {
    vary a = heap(40);
    vary tests = read();
    cycle tests > 0 {
        bind n = read();
        bind start = read();
        bind seed = read();
        vary j = 0;
        cycle j < n { a[j] <- j + seed; j <- j + 1; }
        vary r = start;
        cycle r < 11 {
            j <- 0;
            cycle j < n { a[j] <- a[j] - r + j * 5 + seed; j <- j + 1; }
            r <- r + 1;
        }
        show j;
        show r;
        vary total = seed;
        r <- start;
        cycle r < 9 {
            j <- 0;
            cycle j < n { total <- total + (a[j] - r) * 7; j <- j + 1; }
            r <- r + 1;
        }
        show total;
        j <- 0;
        cycle j < n { show a[j]; j <- j + 1; }
        tests <- tests - 1;
    }
    give 0;
}
"""
    cases = [(n, start, seed) for n in range(36) for start in (-2, 0, 3, 8, 9, 10, 12)
             for seed in (-7, 2**63 - 1)]
    payload = f"{len(cases)}\n"
    expected = []
    for n, start, seed in cases:
        payload += f"{n}\n{start}\n{seed}\n"
        data = [signed(j + seed) for j in range(n)]
        for r in range(start, 11):
            for j in range(n):
                data[j] = signed(data[j] - r + j * 5 + seed)
        total = signed(seed + sum((a - r) * 7 for r in range(start, 9) for a in data))
        expected.extend([n, max(start, 11), total, *data])
    for flags in (["--compiler=c", "-O3"], ["--no-vectorize", "-O3"], ["-O2"], ["-O3"]):
        ir = build(sweeps, *flags)
        out = sp.check_output([exe], cwd=work, input=payload, text=True, timeout=20)
        assert list(map(int, out.split())) == expected, flags
        assert ir.count(".repeat:") == (2 if len(flags) == 1 else 0)
        if len(flags) == 1:
            assert len(re.findall(r"\.enough = icmp uge i64 %av\d+\.count, 4\b", ir)) == 2

    for changed in (sweeps.replace(
            "j <- 0;\n            cycle j < n", "j <- 0;\n            cycle j < r"),
            sweeps.replace("r <- r + 1", "r <- r + 2"),
            sweeps.replace("r <- r + 1", "show r; r <- r + 1"),
            sweeps.replace("a[j] - r", "a[j] * r - r")):
        assert ".repeat:" not in build(changed, "-O3")
