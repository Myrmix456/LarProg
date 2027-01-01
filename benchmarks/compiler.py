"""Measure standalone compiler front-end RSS and latency, including LLVM emission."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
from statistics import median
import tempfile

from measure import measure


def sources(folder, size):
    small = folder / "tiny.larp"
    small.write_text("task main() -> i64 { show 42; give 0; }")
    yield "tiny", small
    many = folder / "tasks.larp"
    many.write_text("task chain0() -> i64 { give 0; }\n" + "".join(
        f"task chain{i}() -> i64 {{ give chain{i-1}() + 1; }}\n" for i in range(1, size)) +
        f"task main() -> i64 {{ show chain{size-1}(); give 0; }}")
    yield "tasks", many
    types = folder / "types.larp"
    types.write_text("record Box[T] { value: T; }\n" + "".join(
        f"record R{i} {{ x: i64; }}\n" for i in range(size)) +
        "task main() -> i64 {\n" + "".join(
        f"when true {{ bind a = Box[R{i}](R{i}({i})); show a.value.x; }}\n" for i in range(size)) +
        "give 0; }")
    yield "types", types


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("checker", type=Path, help="path to larc-check")
    parser.add_argument("--bootstrap", type=Path, default=Path(__file__).resolve().parents[1] / "bootstrap")
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--size", type=int, default=3000)
    args = parser.parse_args()
    if args.size <= 0 or args.runs <= 0:
        parser.error("size and runs must be positive")
    checker = args.checker.resolve()
    std = Path(__file__).resolve().parents[1] / "std"
    report = dict(platform=platform.platform(), size=args.size, runs=args.runs,
                  checker_sha256=hashlib.sha256(checker.read_bytes()).hexdigest(), cases={})
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        cases = dict(sources(folder, args.size))
        cases["bootstrap"] = args.bootstrap.resolve() / "check.larp"
        for name, path in cases.items():
            for mode in ("check", "llvm"):
                samples = []
                digest = None
                command = [checker, path, "--std", std]
                if mode == "llvm":
                    command.append("--llvm")
                for i in range(args.runs + 1):
                    out, err, stats = measure(command, b"", folder, timeout=180)
                    current = hashlib.sha256(out).hexdigest()
                    if err or not out or (digest and current != digest):
                        raise RuntimeError((name, mode, err, current, digest))
                    digest = current
                    if i:
                        samples.append(stats)
                report["cases"][name + "-" + mode] = dict(
                    sha256=digest, samples=samples,
                    median={k: median(s[k] for s in samples) for k in samples[0]})
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
