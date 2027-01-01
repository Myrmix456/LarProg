"""Fast correctness checks only. CI wall times are not performance baselines."""
import json
from collections import Counter
import runpy
from pathlib import Path
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()
runner = root / "benchmarks/run.py"
checker = larc.with_name("larc-check" + larc.suffix)
frontend = json.loads(sp.check_output([sys.executable, runner.with_name("compiler.py"),
                                      checker, "--runs", "1", "--size", "64"], timeout=120))
assert set(frontend["cases"]) == {case + "-" + mode for case in ("tiny", "tasks", "types", "bootstrap")
                                 for mode in ("check", "llvm")}
for result in frontend["cases"].values():
    assert result["samples"] == [result["median"]] and len(result["sha256"]) == 64
if sys.platform == "win32":
    args = [sys.executable, runner.with_name("windows_build.py"), larc, "--size", "32", "--runs", "1"]
    backend = Path(larc.with_name("larc.paths").read_text(encoding="utf8").splitlines()[2])
    if backend.stem.lower() == "zig":
        args.append("--low-memory")
    native = json.loads(sp.check_output(args, timeout=180))
    assert set(native["cases"]) == {"tiny", "tasks", "types"}
    for case in native["cases"].values():
        for sample in [case["warmup"], *case["samples"]]:
            assert sample["peak_commit"] >= sample["largest_process"] > 0, sample
            assert sample["exe_bytes"] > 0 and sample["wall_ms"] > 0, sample
sys.path.insert(0, str(runner.parent))
compare_latency = runpy.run_path(str(runner.with_name("latency_report.py")))["compare"]
for value, expected_status in ((105, "within_limit"), (106, "regression")):
    pair = {"before": {"samples": [{"p99_us": 100}] * 30},
            "after": {"samples": [{"p99_us": value}] * 30}}
    assert compare_latency(pair)["status"] == expected_status
pair["after"]["samples"][:15] = [{"p99_us": 100}] * 15
assert compare_latency(pair)["status"] == "inconclusive"
order = runpy.run_path(str(runner))["balanced_order"]
for count in range(1, 8):
    repeats = 1 + count % 2
    rows = [order(list(range(count)), i) for i in range(count * repeats)]
    for column in zip(*rows):
        assert Counter(column) == {j: repeats for j in range(count)}
    assert Counter(pair for row in rows for pair in zip(row, row[1:])) == {
        (a, b): repeats for a in range(count) for b in range(count) if a != b}

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    latency = runner.with_name("latency.py")
    timing = json.loads(sp.check_output([sys.executable, latency, larc, "--events", "137",
                                        "--batch", "13", "--runs", "1", "--raw"],
                                       cwd=work, timeout=180))
    assert set(timing["workers"]) == {"1", "2", "4"}
    for variant in timing["workers"].values():
        row, = variant["samples"]
        values = sorted(row["latency_us"])
        assert len(values) == 137 and values[-1] == row["max_us"]
        for rank, index in ((50, 68), (95, 130), (99, 135)):
            assert row[f"p{rank}_us"] == values[index]
    backlog = root / "benchmarks/backlog.larp"
    proc = sp.run([larc, "run", backlog, "-O3"], input="16385\n", text=True,
                  capture_output=True, cwd=work, timeout=120)
    assert (proc.returncode, proc.stdout, proc.stderr) == (0, "16385\n", ""), proc
    groups = runner.with_name("groups.py")
    report = json.loads(sp.check_output([sys.executable, groups, larc, "--groups", "257"],
                                        cwd=work, timeout=120))
    assert report["jobs"] == 257 * 64 and report["groups"] == 257
    assert report["peak_bytes"] > 0 and report["wall_ms"] > 0
    assert sp.run([sys.executable, groups, larc, "--groups", "0"], cwd=work,
                  capture_output=True, timeout=30).returncode == 2
    if sys.platform == "win32":
        # Run the timeout probe under a second deadline so regressions fail fast.
        probe = """from measure import measure
import subprocess, sys
try:
    measure([sys.executable, '-c', 'import time; time.sleep(60)'], b'', '.', timeout=0.2)
except subprocess.TimeoutExpired:
    sys.exit(0)
sys.exit(1)
"""
        sp.run([sys.executable, "-c", probe], cwd=runner.parent, check=True, timeout=10)
    sizes = work / "sizes.json"
    sp.run([sys.executable, runner.with_name("sizes.py"), larc, "--runs", "1",
            "--sizes", "7", "64", "129", "--output", sizes], cwd=work,
           check=True, stdout=sp.DEVNULL, timeout=120)
    sweep = json.loads(sizes.read_text(encoding="utf8"))["cases"]
    assert list(sweep) == ["7", "64", "129"]
    for row in sweep.values():
        assert set(row["us"]) == {"base", "auto", "library"}
        assert all(len(v) == 1 and v[0] > 0 for v in row["us"].values())
    results = work / "quick.json"
    job = sp.run([sys.executable, runner, larc, "LP", "--profile", "--quick", "--runs", "2",
                  "--all-cases", "--build-runs", "1",
                  "--output", results], cwd=work, capture_output=True, timeout=180)
    assert job.returncode == 0, (job.stdout, job.stderr)
    data = json.loads(results.read_text(encoding="utf8"))
    assert set(data["cases"]) == {"startup", "fib", "math", "sort", "array",
                                  "large", "text", "alloc", "threads", "text-long", "map", "reduce"}
    assert len(data["builds"]["LP"]["repeat_ms"]) == 1
    assert data["builds"]["LP"]["repeat_ms"][0] > 0
    profile = data["profile_us"]
    assert {"symbols", "types_constants", "ownership", "load_parse"} <= set(profile["compiler"])
    assert {"llvm_ir", "native_backend", "mir", "read_ir"} <= set(profile["suite"])
    for phases in profile.values():
        for samples in phases.values():
            assert len(samples) == 2 and min(samples) >= 0
    assert data["cases"]["fib"]["answer"] == 144
    assert data["builds"]["LP"]["binary_bytes"] > 0
    source = work / "sorting.larp"
    source.write_text("""use std.collections as seq;
task main() -> i64 {
    bind n = read();
    vary a = heap(n + 2);
    vary i = 0;
    cycle i < n + 2 {
        a[i] <- read();
        i <- i + 1;
    }
    bind count = seq::insertion_sort(edit(a[1:n + 1]));
    show count;
    i <- 0;
    cycle i < n + 2 {
        show a[i];
        i <- i + 1;
    }
    give 0;
}
""", encoding="utf8")
    sp.run([larc, "build", source, "-O3"], cwd=work, check=True)
    binary = work / ("sorting.exe" if sys.platform == "win32" else "sorting")
    sort_cases = []
    for n in (0, 1, 2, 3, 7, 8, 9, 15, 16, 17, 18, 19, 65):
        sort_cases.extend((list(range(n)), list(reversed(range(n))), [i * 13 % 11 - 5 for i in range(n)]))
    # Force both shifts across block boundaries, then insert an unpaired key.
    for pair in ((8, 16), (16, 8), (0, 0), (-1, 33)):
        sort_cases.append([*range(33), *pair, -2])
    for values in sort_cases:
        n = len(values)
        payload = "".join(f"{x}\n" for x in [n, 99, *values, -99])
        output = sp.check_output([binary], input=payload, text=True, timeout=10)
        assert list(map(int, output.split())) == [n, 99, *sorted(values), -99]
    for case in data["cases"].values():
        rows = case["samples"]["LP"]
        assert len(rows) == 2
        for row in rows:
            assert row["peak_bytes"] > 0 and row["wall_ms"] > 0 and row["cpu_ms"] >= 0

    # Use different constants and offsets from the timed workloads. Compare
    # both compilers against independent references, including observable calls.
    program = """
task steps(n: i64) -> i64 {
    when n < 3 { give n; }
    give steps(n - 1) + steps(n - 3);
}
task trace(n: i64) -> i64 {
    show n;
    when n < 3 { give n; }
    give trace(n - 1) + trace(n - 3);
}
"""
    for function, seed in (("fold", 0), ("negative", -91)):
        program += """
task %s(n: i64) -> i64 {
    bind s = input();
    vary x = %d;
    vary i = 0;
    cycle i < n {
        x <- (x * 17 + s[i %% len(s)]) %% 65521;
        i <- i + 1;
    }
    give x;
}
""" % (function, seed)
    program += """
task main() -> i64 {
    show trace(7);
    vary count = read();
    cycle count > 0 {
        show steps(read());
        count <- count - 1;
    }
    count <- read();
    cycle count > 0 {
        bind n = read();
        show fold(n);
        show negative(n);
        count <- count - 1;
    }
    give 0;
}
"""
    calls = []

    def trace(n):
        calls.append(n)
        return n if n < 3 else trace(n - 1) + trace(n - 3)

    calls.append(trace(7))
    values = [0, 1, 2]
    for i in range(3, 141):
        values.append((values[-1] + values[-3] + 2**63) % 2**64 - 2**63)
    texts = [(-5, ""), (0, ""), (1, "z"), (73, "π💡Ж")]
    texts.extend((n, s) for n in (3, 4, 7, 8, 9, 15, 16, 17, 256, 511)
                 for s in ("abcdefgh", "abcde"))
    for mode in ("c", "larprog"):
        src = work / f"loops_{mode}.larp"
        src.write_text(program, encoding="utf8")
        sp.run([larc, "build", src, "-O3", "--emit-ir", f"--compiler={mode}"],
               cwd=work, check=True, timeout=120)
        if mode == "larprog":
            ir = src.with_suffix(".ll").read_text(encoding="utf8")
            assert "memo.body" in ir and "chunk.start" in ir
        # Only the optimized build should traverse more keys than the cache
        # holds. The seed would take exponential time on these inputs.
        keys = [-2**63, -1, *range(19)]
        if mode == "larprog":
            keys.extend(range(19, len(values)))
        lines = [str(len(keys)), *map(str, keys), str(len(texts))]
        expected = calls + [k if k < 0 else values[k] for k in keys]
        for n, s in texts:
            lines.extend([str(n), s, s])
            for x in (0, -91):
                for i in range(n):
                    x = x * 17 + ord(s[i % len(s)])
                    x = x % 65521 if x >= 0 else -(-x % 65521)
                expected.append(x)
        exe = src.with_suffix(".exe" if sys.platform == "win32" else "")
        out = sp.check_output([exe], cwd=work, input=("\n".join(lines) + "\n").encode(), timeout=20)
        assert list(map(int, out.split())) == expected, mode
        empty = sp.run([exe], cwd=work, input=b"0\n1\n80\n\n", capture_output=True, timeout=10)
        assert empty.returncode == 2 and b"division" in empty.stderr, mode

    # Deterministic fixtures exercise the exit policy without imposing timing
    # thresholds on shared CI runners.
    report = root / "benchmarks/report.py"
    base = work / "base.json"
    changed = work / "changed.json"
    md = work / "report.md"
    summary = work / "report.json"
    data["runs"] = 5
    for case in data["cases"].values():
        case["samples"]["LP"] = [
            {"wall_ms": 100, "cpu_ms": 50, "peak_bytes": 4096} for _ in range(5)]
    for phases in data["profile_us"].values():
        for key in phases:
            phases[key] = [100] * 5
    base.write_text(json.dumps(data), encoding="utf8")

    def compare(status):
        changed.write_text(json.dumps(data), encoding="utf8")
        p = sp.run([sys.executable, report, changed, "--baseline", base, "--output", md,
                    "--json", summary, "--fail-on-regression"], capture_output=True, cwd=work)
        assert p.returncode == status, (p.stdout, p.stderr)
        if status != 2:
            return json.loads(summary.read_text(encoding="utf8"))

    assert compare(0)["regressions"] == 0
    assert "Rebuilds after initial build" in md.read_text(encoding="utf8")
    data["builds"]["LP"]["repeat_ms"].append(100)
    compare(2)
    data["builds"]["LP"]["repeat_ms"].pop()
    data["builds"]["LP"]["build_ms"] *= 10
    for row, noisy in zip(data["cases"]["sort"]["samples"]["LP"], [70, 90, 120, 150, 180]):
        row["wall_ms"] = noisy
    assert compare(0)["regressions"] == 0
    assert "noisy" in md.read_text(encoding="utf8")
    data["profile_us"]["suite"]["mir"] = [125] * 5
    for row in data["cases"]["threads"]["samples"]["LP"]:
        row["wall_ms"] = 130
        row["peak_bytes"] *= 2
    assert compare(1)["regressions"] == 3
    assert "mir_us" in md.read_text(encoding="utf8")
    data["machine"]["cpu"] = "incompatible"
    compare(2)
