"""Optimized, checked, repeated LarProg and native competitor benchmarks."""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import statistics
import sys
import subprocess as sp
import tempfile
import time

from measure import measure

SRC = Path(__file__).resolve().parent
LANGUAGES = {"LP": "larp", "C": "c", "Rust": "rs", "Go": "go", "Zig": "zig", "Goose": "goose"}
SOURCES = {**LANGUAGES, "LP-base": "larp", "LP-nohint": "larp", "C++": "c"}
EXE = "suite.exe" if os.name == "nt" else "suite"
TEXT = b"LarProg-2026:strings-and-arrays!"
# dispatch ID, normal size, smoke-test size
CASES = {
    "startup": (0, 0, 0),
    "fib": (0, 38, 12),
    "math": (1, 20000000, 101),
    "sort": (2, 16000, 113),
    "array": (3, 524288, 127),
    "large": (3, 4194304, 4096),
    "text": (4, 1500000, 211),
    "alloc": (5, 100000, 113),
    "threads": (6, 12000000, 117),
}
# Keep historical nine-case runs comparable. Request longer probes explicitly.
EXTRA_CASES = {"text-long": (4, 15000000, 2110),
               "map": (8, 524291, 131), "reduce": (9, 524291, 131)}


def compute(n):
    # Independent reference for x <- a*x + b (mod m) using a geometric series.
    a, m = 48271, 2147483647
    p = pow(a, n, m)
    return (p + 17 * (p - 1) * pow(a - 1, -1, m)) % m


def expected(mode, n):
    if mode in (8, 9):
        # 64 passes. The reduction reads i+1, the update starts at zero.
        first = 0 if mode == 8 else 1
        indices = n * (n - 1) // 2
        return (1 if mode == 8 else 3) * (64 * indices + n * sum(range(first, first + 64)))
    if mode == 0:
        a, b = 0, 1
        for _ in range(n):
            a, b = b, a + b
        return a
    if mode == 1:
        return compute(n)
    if mode in (2, 3):
        def value(i):
            return (i * 7919 + 31) % 65521
        lookup = sorted(map(value, range(n))).__getitem__ if mode == 2 else value
        return sum(lookup(i * 7919 % n) * (i % 97 + 1) for i in range(n))
    if mode == 4:
        x = 0
        for i in range(n):
            x = (x * 31 + TEXT[i % len(TEXT)]) % 1000000007
        return x
    if mode == 5:
        x = 0
        for i in range(n):
            x += (i + x % (256 + i % 31)) % 65521
        return x
    if mode == 6:
        return compute(n) + compute(n + 1)
    raise ValueError(mode)


def commands(lang, larc, clang=False):
    src = "suite." + SOURCES[lang]
    cc = ["clang", "-O3"] if clang else ["zig", "cc", "-O3"]
    if os.name != "nt":
        cc.append("-pthread")
    return {
        "LP": [[str(larc), "build", src, "-O3"]],
        "LP-nohint": [[str(larc), "build", src, "-O3"]],
        "LP-base": [[str(larc), "build", src, "-O3", "--no-vectorize"]],
        "C": [cc + [src, "-o", EXE]],
        "C++": [cc + ["-x", "c++", "-std=c++17", src, "-o", EXE]],
        "Rust": [["rustc", "-C", "opt-level=3", src, "-o", EXE]],
        "Go": [["go", "build", "-o", EXE, src]],
        "Zig": [["zig", "build-exe", src, "-O", "ReleaseFast", "-lc", "-femit-bin=" + EXE]],
        "Goose": [["goose", "-o", "generated.c", "--standalone", "-O2", "--offline", src],
                  cc + ["generated.c", "-o", EXE] + (["-lm", "-ldl"] if clang else [])],
    }[lang]


def build(lang, larc, folder, clang=False):
    folder.mkdir()
    source = "suite." + SOURCES[lang]
    data = (SRC / source).read_bytes()
    (folder / source).write_bytes(data)
    steps = commands(lang, larc, clang)
    start = time.perf_counter_ns()
    for cmd in steps:
        sp.run(cmd, check=True, cwd=folder, timeout=300)
    ms = (time.perf_counter_ns() - start) / 1e6
    return {"build_ms": ms, "binary_bytes": (folder / EXE).stat().st_size,
            "source_sha256": hashlib.sha256(data).hexdigest(),
            "steps": [[Path(cmd[0]).name, *cmd[1:]] for cmd in steps]}


def machine():
    cpu = platform.processor()
    if Path("/proc/cpuinfo").exists():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                cpu = line.split(":", 1)[1].strip()
                break
    return {"os": platform.platform(), "arch": platform.machine(), "cpu": cpu,
            "logical_cpus": os.cpu_count(), "python": platform.python_version()}


def versions(langs, larc, clang=False):
    cmds = {"LP": [larc, "--version"], "Rust": ["rustc", "-V"], "Go": ["go", "version"],
            "Zig": ["zig", "version"], "Goose": ["goose", "--version"]}
    needed = set(langs)
    if needed.intersection(("Goose", "C", "C++")):
        cmds["Clang"] = ["clang", "--version"]
        needed.add("Clang" if clang else "Zig")
    if any(lang.startswith("LP") for lang in langs):
        needed.add("LP")
        config = (larc.parent / "larc.paths").read_text(encoding="utf8").splitlines()
        backend = Path(config[2])
        cmds["backend"] = [backend, "version" if backend.stem == "zig" else "--version"]
        needed.add("backend")
    return {k: sp.check_output(v, text=True, timeout=30).splitlines()[0]
            for k, v in cmds.items() if k in needed}


def checked(path, payload, answer, meter=None, thp=None):
    if meter:
        p = sp.run([meter, path], cwd=path.parent, input=payload, capture_output=True,
                   timeout=65, check=True, env=None if thp is None else dict(os.environ, LARPROG_THP=thp))
        out, err = p.stdout, p.stderr
        fields = err.split()
        if len(fields) != 5 or fields[0] != b"wait4" or not all(v.isdigit() for v in fields[1:]):
            raise ValueError(f"{path}: invalid measurement {err[:200]!r}")
        ns, us, kib, faults = map(int, fields[1:])
        if not ns or not kib:
            raise ValueError(f"{path}: missing process time or RSS")
        metrics = {"wall_ms": ns / 1e6, "cpu_ms": us / 1e3, "peak_bytes": kib * 1024}
        metrics["minor_faults"] = faults
        err = b""
    else:
        out, err, metrics = measure([path], payload, path.parent)
    if out.strip() != str(answer).encode() or err:
        raise ValueError(f"{path}: expected {answer}, got {out[:200]!r}, stderr {err[:200]!r}")
    return metrics


def profile(larc, folder, count):
    # Separate invocations keep profiler overhead out of the measured builds.
    tasks = {"suite": ["build", "suite.larp", "-O3"],
             "compiler": ["check", str(SRC.parent / "bootstrap/check.larp")]}
    result = {}
    for task, command in tasks.items():
        phases = {}
        for _ in range(count):
            proc = sp.run([larc, *command, "--profile"], cwd=folder, capture_output=True,
                          text=True, timeout=300, check=True)
            sample = {}
            for line in proc.stderr.splitlines():
                if not line.startswith("larc-profile-v1 "):
                    raise ValueError(f"unexpected profile line: {line}")
                _, key, value = line.split()
                if not value.isdigit() or key in sample:
                    raise ValueError(f"bad phase: {line}")
                sample[key] = int(value)
            if not sample or (phases and sample.keys() != phases.keys()):
                raise ValueError(f"incomplete {task} profile")
            for key, value in sample.items():
                phases.setdefault(key, []).append(value)
        result[task] = phases
    return result


def balanced_order(langs, iteration):
    """Williams design. Balance positions and within-round predecessors."""
    n = len(langs)
    row = [langs[(iteration + (j + 1) // 2 * (1 if j % 2 else -1)) % n]
           for j in range(n)]
    return row[::-1] if n % 2 and iteration // n % 2 else row


def run(args, work):
    langs = args.languages or list(LANGUAGES)
    larc = args.larc.resolve()
    result = {"schema": 1, "machine": machine(), "tools": versions(langs, larc, args.clang),
              "created": dt.datetime.now(dt.timezone.utc).isoformat(),
              "quick": args.quick, "warmups": args.warmups, "runs": args.runs,
              "builds": {}, "cases": {}}
    meter = None
    if args.clang:
        meter = work / "linux_measure"
        sp.run(["clang", "-O2", SRC / "linux_measure.c", "-o", meter], check=True)
        result["machine"]["meter"] = "native-wait4"
    for lang in langs:
        print(f"Building {lang}", flush=True)
        result["builds"][lang] = build(lang, larc, work / lang, args.clang)
    if args.build_runs:
        # The initial builds prime caches. Each additional invocation gets
        # fresh source/output paths, so an existing executable cannot be reused.
        for i in range(args.build_runs):
            folder = work / f"repeat-{i}"
            folder.mkdir()
            for lang in balanced_order(langs, i):
                row = build(lang, larc, folder / lang, args.clang)
                result["builds"][lang].setdefault("repeat_ms", []).append(row["build_ms"])
        print("rebuild", " ".join(f"{lang}={statistics.median(row['repeat_ms']):.3f}ms"
                                  for lang, row in result["builds"].items()), flush=True)
    available = CASES | EXTRA_CASES
    for name in (available if args.all_cases else args.case or CASES):
        mode, normal, small = available[name]
        n = small if args.quick else normal
        if args.scalar_sort and mode == 2:
            mode = 7
        payload = f"{n * 10 + mode}\n".encode() + (TEXT + b"\n" if mode == 4 else b"")
        answer = expected(2 if mode == 7 else mode, n)
        samples = {lang: [] for lang in langs}
        for i in range(args.runs + args.warmups):
            for lang in balanced_order(langs, i - args.warmups):
                thp = None
                if "LP-nohint" in langs and lang.startswith("LP"):
                    thp = "0" if lang == "LP-nohint" else "1"
                sample = checked(work / lang / EXE, payload, answer, meter, thp)
                if i >= args.warmups:
                    samples[lang].append(sample)
        result["cases"][name] = {"input": payload.decode(), "answer": answer, "samples": samples}
        print(name, " ".join(f"{lang}={statistics.median(s['wall_ms'] for s in rows):.3f}ms"
                             for lang, rows in samples.items()), flush=True)
    if args.profile:
        result["profile_us"] = profile(larc, work / "LP", args.runs)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("larc", type=Path)
    parser.add_argument("languages", nargs="*", help="Default LP C Rust Go Zig Goose. Optional C++ uses the C workload in C++17 mode, LP-base disables the LP loop pass, LP-nohint disables the ARM64 huge page hint")
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--case", action="append", choices=CASES | EXTRA_CASES)
    selection.add_argument("--all-cases", action="store_true", help="include long text, map and reduce")
    parser.add_argument("--build-runs", type=int, default=0, help="timed rebuilds after initial build")
    parser.add_argument("--runs", type=int, default=9)
    parser.add_argument("--warmups", type=int, default=1)
    parser.add_argument("--profile", action="store_true", help="record separate LP compiler phase samples")
    parser.add_argument("--quick", action="store_true")
    parser.add_argument("--clang", action="store_true", help="use Clang for C and Goose on Linux")
    parser.add_argument("--scalar-sort", action="store_true", help="run the original LP insertion loop")
    parser.add_argument("--output", type=Path, default=Path("build/benchmarks.json"))
    args = parser.parse_args()
    if args.clang and not sys.platform.startswith("linux"):
        parser.error("--clang requires Linux")
    if args.scalar_sort and args.languages != ["LP"]:
        parser.error("--scalar-sort requires LP alone")
    if args.profile and args.languages and "LP" not in args.languages:
        parser.error("--profile requires LP")
    if args.runs < 1 or args.warmups < 0 or args.build_runs < 0:
        parser.error("runs must be positive and warmups and build-runs nonnegative")
    if set(args.languages) - SOURCES.keys() or len(set(args.languages)) != len(args.languages):
        parser.error("choose each language at most once from LP LP-base LP-nohint C C++ Rust Go Zig Goose")
    if "LP-nohint" in args.languages and (not args.clang or platform.machine() != "aarch64" or sys.platform != "linux"):
        parser.error("LP-nohint requires Linux aarch64 with --clang")
    if args.case and len(set(args.case)) != len(args.case):
        parser.error("duplicate case")
    with tempfile.TemporaryDirectory() as temp:
        result = run(args, Path(temp).resolve())
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf8")
    print(args.output)


if __name__ == "__main__":
    main()
