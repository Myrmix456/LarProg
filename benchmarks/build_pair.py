"""Alternate two native drivers and verify every resulting executable."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
from statistics import median
import subprocess as sp
import tempfile
import time

from compiler import sources


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--size", type=int, default=3000)
    args = parser.parse_args()
    if args.size <= 0 or args.runs <= 0:
        parser.error("size and runs must be positive")
    drivers = [args.before.resolve(), args.after.resolve()]
    report = dict(platform=platform.platform(), size=args.size, runs=args.runs,
                  driver_sha256=[hashlib.sha256(d.read_bytes()).hexdigest() for d in drivers],
                  cases={})
    expected = {"tiny": ["42"], "tasks": [str(args.size - 1)],
                "types": list(map(str, range(args.size)))}
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, src in sources(root, args.size):
            for mode in ("full", "incremental"):
                samples = {"before": [], "after": []}
                for rep in range(args.runs + 1):
                    for index in ((0, 1) if rep % 2 == 0 else (1, 0)):
                        key = ("before", "after")[index]
                        work = root / name / mode / key
                        work.mkdir(parents=True, exist_ok=True)
                        driver = drivers[index]
                        cmd = [driver, "build", src, "-O0", "--profile"]
                        if mode == "incremental":
                            cmd.append("--incremental")
                        start = time.perf_counter_ns()
                        build = sp.run(cmd, cwd=work, capture_output=True, timeout=180)
                        elapsed = (time.perf_counter_ns() - start) / 1e6
                        if build.returncode:
                            raise RuntimeError(build.stderr)
                        if mode == "incremental":
                            for phase in ("frontend", "object"):
                                event = phase + ("_cache_hit" if rep else "_cache_miss")
                                if event.encode() not in build.stderr:
                                    raise RuntimeError((event, build.stderr))
                        exe = work / (name + driver.suffix)
                        run = sp.run([exe], cwd=work, capture_output=True, text=True, timeout=30)
                        if run.returncode or run.stderr or run.stdout.splitlines() != expected[name]:
                            raise RuntimeError((key, name, mode, run))
                        exe.unlink()
                        if rep:
                            samples[key].append(elapsed)
                report["cases"][name + "-" + mode] = dict(
                    wall_ms=samples, median_ms={k: median(v) for k, v in samples.items()})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
