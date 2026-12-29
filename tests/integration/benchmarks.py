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
sys.path.insert(0, str(runner.parent))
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
                  "--output", results], cwd=work, capture_output=True, timeout=180)
    assert job.returncode == 0, (job.stdout, job.stderr)
    data = json.loads(results.read_text(encoding="utf8"))
    assert set(data["cases"]) == {"startup", "fib", "math", "sort", "array",
                                  "large", "text", "alloc", "threads"}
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
    for n in (0, 1, 7, 8, 9, 15, 16, 17, 65):
        for values in (list(range(n)), list(reversed(range(n))), [i * 13 % 11 - 5 for i in range(n)]):
            payload = "".join(f"{x}\n" for x in [n, 99, *values, -99])
            output = sp.check_output([binary], input=payload, text=True, timeout=10)
            assert list(map(int, output.split())) == [n, 99, *sorted(values), -99]
    for case in data["cases"].values():
        rows = case["samples"]["LP"]
        assert len(rows) == 2
        for row in rows:
            assert row["peak_bytes"] > 0 and row["wall_ms"] > 0 and row["cpu_ms"] >= 0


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
