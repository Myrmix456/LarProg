"""Fast correctness checks only. CI wall times are not performance baselines."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()
runner = root / "benchmarks/run.py"

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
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
    for case in data["cases"].values():
        rows = case["samples"]["LP"]
        assert len(rows) == 2
        for row in rows:
            assert row["peak_bytes"] > 0 and row["wall_ms"] > 0 and row["cpu_ms"] >= 0
