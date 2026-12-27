"""Run from repository root with path to larc and optional language names."""
from pathlib import Path
import os, subprocess as sp, sys, time, statistics, tempfile, platform

src = Path(__file__).resolve().parent
larc = Path(sys.argv[1]).resolve()
exe = "fib.exe" if os.name == "nt" else "fib"
commands = {
    "LP": [larc, "build", src/"fib.larp", "-O3"],
    "C": ["zig", "cc", "-O3", src/"fib.c", "-o", exe],
    "Rust": ["rustc", "-C", "opt-level=3", src/"fib.rs", "-o", exe],
    "Go": ["go", "build", "-o", exe, src/"fib.go"],
    "Zig": ["zig", "build-exe", src/"fib.zig", "-O", "ReleaseFast", "-lc", "-femit-bin="+exe],
}
print(platform.platform(), platform.processor(), flush=True)
for lang in sys.argv[2:] or commands:
    with tempfile.TemporaryDirectory() as d:
        path = Path(d)/exe
        start = time.perf_counter()
        sp.run(commands[lang], cwd=d, check=True)
        print(lang, "build ms", round((time.perf_counter()-start)*1000, 2), "bytes", path.stat().st_size, flush=True)
        for arg, expected in [(0, 0), (38, 39088169)]:
            times = []
            for _ in range(10):
                start = time.perf_counter()
                output = sp.check_output([path], input=f"{arg}\n", text=True)
                times.append(round((time.perf_counter()-start)*1000, 3))
                if output.strip() != str(expected):
                    raise ValueError((lang, output, expected))
            print(lang, arg, "median ms", statistics.median(times[1:]), times[1:], flush=True)
