"""Measure closed-loop bursts from before spawn_in to the worker's final clock read.

The monotonic clock has microsecond resolution. Each fresh process warms up
one burst. Process CPU, wall time and peak memory include startup and output.
The internal elapsed time excludes warmup and printing. No rejected or timed
out job may disappear from the distribution: any failure aborts the run.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
from statistics import median
import subprocess as sp
import sys
import tempfile

from measure import measure


def expected(index):
    value = index & 4095
    for _ in range(32):
        value = (109 * value + 89) % 4096
        value ^= value // 8
    return value


def sample(exe, events, batch, timeout, checks, raw):
    output, errors, stats = measure([exe], f"{events}\n{batch}\n".encode(), exe.parent, timeout)
    lines = output.splitlines()
    if errors or len(lines) != events + 1:
        raise RuntimeError((errors, len(lines), events + 1))
    elapsed = int(lines[0])
    delays = []
    for index, line in enumerate(lines[1:]):
        us, result = divmod(int(line), 4096)
        if result != checks[index % 4096] or not 0 <= us <= elapsed:
            raise RuntimeError((index, result, checks[index % 4096], us, elapsed))
        delays.append(us)
    if raw:
        stats["latency_us"] = delays.copy()
    delays.sort()
    for percentile in (50, 95, 99):
        rank = (percentile * events + 99) // 100
        stats[f"p{percentile}_us"] = delays[rank - 1]
    return dict(elapsed_us=elapsed, max_us=delays[-1], **stats)


def run(args):
    driver = args.driver.resolve()
    source = Path(__file__).with_suffix(".larp")
    checks = [expected(i) for i in range(min(args.events, 4096))]
    results = {str(n): [] for n in args.workers}
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        exe = folder / ("latency" + driver.suffix)
        sp.run([driver, "build", source, "-O3"], cwd=folder, check=True, timeout=180,
               stdout=sys.stderr)
        report = dict(platform=platform.platform(), events=args.events, batch=args.batch,
                      runs=args.runs, warmup_events=args.batch, quantile="nearest rank",
                      interval="before spawn_in to worker clock before return",
                      source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                      driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(),
                      binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                      order=[], workers={})
        previous = os.environ.get("LARPROG_WORKERS")
        try:
            for rep in range(args.runs):
                offset = rep % len(args.workers)
                order = args.workers[offset:] + args.workers[:offset]
                report["order"].append(order)
                for workers in order:
                    os.environ["LARPROG_WORKERS"] = str(workers)
                    result = sample(exe, args.events, args.batch, args.timeout, checks, args.raw)
                    results[str(workers)].append(result)
        finally:
            if previous is None:
                os.environ.pop("LARPROG_WORKERS", None)
            else:
                os.environ["LARPROG_WORKERS"] = previous
    for workers, samples in results.items():
        report["workers"][workers] = dict(
            samples=samples, median={k: median(s[k] for s in samples)
                                     for k in samples[0] if k != "latency_us"})
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("--events", type=int, default=16384)
    parser.add_argument("--batch", type=int, default=64)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=60, help="seconds per process")
    parser.add_argument("--workers", type=int, nargs="+", default=[1, 2, 4], choices=range(1, 5))
    parser.add_argument("--raw", action="store_true", help="include every latency in submission order")
    args = parser.parse_args()
    if not 1 <= args.batch <= args.events <= (2**63 - 1) // 8 or min(args.runs, args.timeout) < 1:
        parser.error("require 1 <= batch <= events, positive runs and timeout")
    if min(args.workers) < 1 or len(set(args.workers)) != len(args.workers):
        parser.error("worker limits must be distinct positive numbers")
    print(json.dumps(run(args), indent=2))
