"""Time checked reductions inside the child, excluding process startup."""
import argparse
import json
import os
from pathlib import Path
import statistics
import subprocess as sp
import tempfile

from run import balanced_order, machine, versions

DEFAULT = [3, 4, 7, 8, 11, 12, 15, 16, 31, 32, 63, 64, 65, 79, 80, 81,
           128, 257, 1024, 8192, 131072, 524288, 4194304]


def expected_checksum(n, rounds, dot):
    if not dot:
        return rounds * n * (n - 1) // 2 + rounds * (rounds + 1) // 2
    # Initial dot is sum(i * (i+1)). Every increment at i contributes
    # i+1 to this and all subsequent passes, including complete wraps.
    full, tail = divmod(rounds, n)
    triangular = n * (n + 1) // 2
    value = rounds * n * (n - 1) * (n + 1) // 3
    value += full * n * (n + 1) * (n + 2) // 6
    value += triangular * (n * full * (full - 1) // 2 + tail * full)
    value += tail * (tail + 1) * (tail + 2) // 6
    return (value + 2**63) % 2**64 - 2**63


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("larc", type=Path)
    parser.add_argument("--sizes", nargs="+", type=int, default=DEFAULT)
    parser.add_argument("--runs", type=int, default=6)
    parser.add_argument("--dot", action="store_true", help="measure two-input dot products")
    parser.add_argument("--output", type=Path, default=Path("build/sizes.json"))
    args = parser.parse_args()
    if args.runs < 1 or len(set(args.sizes)) != len(args.sizes) or any(
            n < 1 or n > 2**24 for n in args.sizes):
        parser.error("use positive runs and unique sizes between 1 and 16777216")
    larc = args.larc.resolve()
    results = {"machine": machine(), "tools": versions(["LP"], larc),
               "runs": args.runs, "operation": "dot" if args.dot else "sum", "cases": {}}
    with tempfile.TemporaryDirectory() as tmp:
        binaries = {}
        for name, flags in (("auto", []), ("base", ["--no-vectorize"])):
            folder = Path(tmp) / name
            folder.mkdir()
            source = Path(__file__).with_name("dot.larp" if args.dot else "sizes.larp").resolve()
            sp.run([larc, "build", source,
                    "-O3", *flags], cwd=folder, check=True, timeout=120)
            binaries[name] = folder / (source.stem + (".exe" if os.name == "nt" else ""))
        binaries["library"] = binaries["auto"]
        print("| elements | auto ns/item | base ns/item | std.simd ns/item |")
        print("| ---: | ---: | ---: | ---: |")
        for n in args.sizes:
            rounds = max(2, (2**21 + n - 1) // n)
            expected = expected_checksum(n, rounds, args.dot)
            samples = {name: [] for name in binaries}
            for i in range(-1, args.runs):
                for name in balanced_order(list(binaries), i):
                    payload = f"{int(name == 'library')}\n{n}\n{rounds}\n"
                    p = sp.run([binaries[name]], input=payload, text=True, capture_output=True,
                               check=True, timeout=60)
                    checksum, us = map(int, p.stdout.split())
                    if p.stderr or checksum != expected or us <= 0:
                        raise ValueError(f"{name} size {n}: {p.stdout!r} {p.stderr!r}")
                    if i >= 0:
                        samples[name].append(us)
            results["cases"][n] = {"rounds": rounds, "checksum": expected, "us": samples}
            times = [statistics.median(v) * 1000 / (rounds * n) for v in samples.values()]
            print(f"| {n} | " + " | ".join(f"{t:.3f}" for t in times) + " |", flush=True)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(results, indent=2) + "\n", encoding="utf8")


if __name__ == "__main__":
    main()
