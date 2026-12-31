"""Use Python integers as an independent oracle for folding and lowering."""
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

driver = Path(sys.argv[1]).resolve()
sign = 1 << 63


def signed(x):
    return (x + sign) % (2 * sign) - sign


edges = [-sign, -sign + 1, -65, -1, 0, 1, 63, 64, 65, sign - 1]
pairs = [(a, b) for a in edges for b in edges]
rng = random.Random(434)
pairs.extend((signed(rng.getrandbits(64)), signed(rng.getrandbits(64))) for _ in range(256))
data = str(len(pairs)) + "\n" + "".join(f"{a}\n{b}\n" for a, b in pairs)
expected = [31, -sign, -5, 508, 3]
for a, b in pairs:
    expected.extend([a & b, a | b, a ^ b, ~a, signed(a << (b & 63)), a >> (b & 63)])

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "bits.larp"

    def invoke(command, *args, error=None):
        p = sp.run([driver, command, src, *args], input=data, text=True,
                   cwd=work, capture_output=True, timeout=120)
        if error:
            assert p.returncode == 1 and error in p.stderr, (args, p.stderr)
        else:
            assert not p.returncode and not p.stderr, (args, p.returncode, p.stderr)
        return p.stdout

    src.write_text("""
const Mask = (1 << 5) - 1;
const Top = 1 << 63;
const Neg = -9 >> 1;
const Fold = ~0 & 255 ^ 3 | 256;
task main() -> i64 {
    show Mask; show Top; show Neg; show Fold;
    show 1 | 2 ^ 3 & 1 << 1 + 1;
    vary left = read();
    cycle left > 0 {
        bind a = read();
        bind b = read();
        show a & b; show a | b; show a ^ b;
        show ~a; show a << b; show a >> b;
        left <- left - 1;
    }
    give 0;
}
""")
    for mode in ("c", "larprog"):
        for opt in ("-O0", "-O3"):
            result = list(map(int, invoke("run", "--compiler=" + mode, opt).splitlines()))
            assert len(result) == len(expected), (mode, opt, len(result))
            for i, (actual, want) in enumerate(zip(result, expected)):
                assert actual == want, (mode, opt, i, actual, want)

    # Force both evaluators through all six operations on negative and
    # large literals. Avoid spelling 2**63 as a positive source literal.
    def literal(x):
        return "(-9223372036854775807 - 1)" if x == -sign else f"({x})"

    declarations, shows, answers = [], [], []
    for i, (a, b) in enumerate(pairs[::7]):
        x, y = literal(a), literal(b)
        declarations.append(f"const C{i} = ((~{x} & {y}) | ({x} << {y})) ^ ({x} >> {y});")
        shows.append(f"show C{i};")
        answers.append(signed(((~a & b) | (a << (b & 63))) ^ (a >> (b & 63))))
    src.write_text("\n".join(declarations + ["task main() -> i64 {"] + shows + ["give 0; }"]))
    for mode in ("c", "larprog"):
        assert list(map(int, invoke("run", "--compiler=" + mode).splitlines())) == answers, mode

    src.write_text("""
task merge[T](a: T, b: T) -> T { give a ^ b; }
task main() -> i64 {
    show u8(129) << 1; show u8(129) >> 7; show ~u32(0);
    show u32(1) << 33; show usize(1) << 62; show byte(13) & u8(7);
    show merge[u32](u32(10), u32(7)); show u32(1) << u32(32);
    give 0;
}
""")
    for opt in ("-O0", "-O3"):
        result = list(map(int, invoke("run", opt).splitlines()))
        assert result == [2, 1, 4294967295, 2, 1 << 62, 5, 13, 1], result
    for expr, code in [("true | false", "E434"), ("~'a'", "E434"),
                       ("1.5 ^ 1.5", "E434"), ("u32(1) & u8(1)", "E301")]:
        src.write_text("task main() -> i64 { show " + expr + "; give 0; }")
        invoke("check", error=code)
    for mask in ("3", "7", "-1"):
        src.write_text("task main() -> i64 { bind xs = [1,2,3,4]; show xs[read() & "
                       + mask + "]; give 0; }")
        invoke("build", "--emit-ir", "-O3")
        assert ("call void @lp_bounds" in src.with_suffix(".ll").read_text()) == (mask != "3")
        exe = src.with_suffix(".exe" if sys.platform == "win32" else "")
        p = sp.run([exe], cwd=work, input="-1\n", text=True, capture_output=True, timeout=15)
        if mask == "3":
            assert p.returncode == 0 and p.stdout.strip() == "4", p
        else:
            assert p.returncode == 2 and not p.stdout, p

    # Interleave variable shifts, an in-place repeated update, a two-buffer
    # operation and a horizontal sum. Every tail length occurs in the corpus.
    src.write_text("""
task main() -> i64 {
    bind n = read();
    vary a = heap(n);
    vary b = heap(n);
    vary out = heap(n);
    vary i = 0;
    cycle i < n { a[i] <- read(); b[i] <- read(); i <- i + 1; }
    i <- 0;
    cycle i < n {
        out[i] <- ((a[i] << b[i]) | (a[i] >> b[i])) ^ (~a[i] & 771);
        i <- i + 1;
    }
    vary pass = 0;
    cycle pass < 3 {
        i <- 0;
        cycle i < n { out[i] <- out[i] ^ pass; i <- i + 1; }
        pass <- pass + 1;
    }
    i <- 0;
    cycle i < n { a[i] <- out[i] ^ b[i]; i <- i + 1; }
    vary total = 0;
    i <- 0;
    cycle i < n { total <- total + ((a[i] & 255) * 3); i <- i + 1; }
    i <- 0;
    cycle i < n { show a[i]; i <- i + 1; }
    show total;
    give 0;
}
""")
    for flags in (("-O3", "--no-vectorize"), ("-O2",), ("-O3",)):
        invoke("build", "--emit-ir", *flags)
        ir = src.with_suffix(".ll").read_text()
        for op in ("xor", "and", "or", "shl", "ashr"):
            assert (f" = {op} <4 x i64>" in ir) == (len(flags) == 1), (op, flags)
        for count in (1, 7, 8, 12, 33, 66, 131, len(pairs)):
            sample = pairs[:count]
            expected = []
            for a, b in sample:
                bits = (a << (b & 63)) | (a >> (b & 63))
                expected.append(signed(bits ^ (~a & 771) ^ 3 ^ b))
            expected.append(sum((v & 255) * 3 for v in expected))
            payload = f"{count}\n" + "".join(f"{a}\n{b}\n" for a, b in sample)
            actual = sp.check_output([exe], cwd=work, input=payload, text=True, timeout=15)
            assert list(map(int, actual.split())) == expected, (count, flags)
