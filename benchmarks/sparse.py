"""Compare process peak RSS on identical sparse writes and reads."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess as sp
import sys
import tempfile

from run import balanced_order, checked, machine, versions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("larc", type=Path)
    parser.add_argument("--runs", type=int, default=8)
    parser.add_argument("--sweep", action="store_true", help="also measure 8 MiB at several densities")
    parser.add_argument("--output", type=Path, default=Path("build/sparse.json"))
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("--runs must be positive")
    larc = args.larc.resolve()
    source = Path(__file__).with_suffix(".larp").resolve()
    cases = [(2**24, 1024)]
    if args.sweep:
        cases.extend((2**20, step) for step in (1024, 256, 64, 16, 8, 4, 2))
    result = {"machine": machine(), "tools": versions(["LP"], larc), "runs": args.runs,
              "cases": []}
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        sp.run([larc, "build", source, "-O3"], cwd=work, check=True, timeout=120)
        exe = work / ("sparse.exe" if os.name == "nt" else "sparse")
        meter = None
        if sys.platform == "linux":
            meter = work / "meter"
            sp.run(["clang", "-O2", source.with_name("linux_measure.c"), "-o", meter], check=True)
        modes = {"heap": 0, "sparse": 1, "auto": 2}
        for n, step in cases:
            entries = n // step
            expected = entries + step * entries * (entries - 1) // 2
            samples = {name: [] for name in modes}
            for i in range(-1, args.runs):
                for name in balanced_order(list(samples), i):
                    payload = f"{modes[name]}\n{n}\n{step}\n".encode()
                    row = checked(exe, payload, expected, meter)
                    if i >= 0:
                        samples[name].append(row)
            for name, rows in samples.items():
                rss = statistics.median(r["peak_bytes"] for r in rows) / 2**20
                wall = statistics.median(r["wall_ms"] for r in rows)
                print(f"n={n} step={step} {name} peak MiB={rss:.3f} wall ms={wall:.3f}")
            result["cases"].append({"length": n, "step": step, "answer": expected, "samples": samples})
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
