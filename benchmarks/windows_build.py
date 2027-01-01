"""Measure peak committed memory for a complete Windows build process tree."""
import _winapi
import argparse
import ctypes as c
import hashlib
import json
from pathlib import Path
import platform
import subprocess as sp
import tempfile
import time
from statistics import median

from compiler import sources

kernel = c.WinDLL("kernel32", use_last_error=True)
kernel.CreateJobObjectW.restype = c.c_void_p
kernel.ResumeThread.restype = c.c_uint32


class Basic(c.Structure):
    _fields_ = [("process_time", c.c_int64), ("job_time", c.c_int64),
                ("flags", c.c_uint32), ("minimum", c.c_size_t), ("maximum", c.c_size_t),
                ("active", c.c_uint32), ("affinity", c.c_size_t),
                ("priority", c.c_uint32), ("scheduling", c.c_uint32)]


class Extended(c.Structure):
    _fields_ = [("basic", Basic), ("io", c.c_uint64 * 6),
                ("process_limit", c.c_size_t), ("job_limit", c.c_size_t),
                ("peak_process", c.c_size_t), ("peak_job", c.c_size_t)]


def check(ok):
    if not ok:
        raise c.WinError(c.get_last_error())


def measure(command, cwd, single_cpu=False, limit_mib=0):
    # Assign the suspended driver before any compiler or linker can start.
    job = c.c_void_p(kernel.CreateJobObjectW(None, None))
    check(job)
    try:
        limits = Extended()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        if single_cpu:
            mask, host = c.c_size_t(), c.c_size_t()
            check(kernel.GetProcessAffinityMask(c.c_void_p(-1), c.byref(mask), c.byref(host)))
            limits.basic.affinity = mask.value & -mask.value
            limits.basic.flags |= 0x10
        if limit_mib:
            limits.job_limit = limit_mib * 1048576
            limits.basic.flags |= 0x200
        check(kernel.SetInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits)))
        start = time.perf_counter_ns()
        process, thread, _, _ = _winapi.CreateProcess(
            None, sp.list2cmdline(command), None, None, False, 4, None, str(cwd), sp.STARTUPINFO())
        try:
            try:
                check(kernel.AssignProcessToJobObject(job, c.c_void_p(process)))
                check(kernel.ResumeThread(c.c_void_p(thread)) != 0xffffffff)
            except BaseException:
                _winapi.TerminateProcess(process, 1)
                raise
            # A cold MinGW cache can take several minutes with one job.
            if _winapi.WaitForSingleObject(process, 900000) != 0:
                raise sp.TimeoutExpired(command, 900)
            elapsed = (time.perf_counter_ns() - start) / 1e6
            code = _winapi.GetExitCodeProcess(process)
            check(kernel.QueryInformationJobObject(job, 9, c.byref(limits), c.sizeof(limits), None))
            if code:
                raise sp.CalledProcessError(code, command)
            return dict(wall_ms=elapsed, peak_commit=limits.peak_job,
                        largest_process=limits.peak_process)
        finally:
            _winapi.CloseHandle(thread)
            _winapi.CloseHandle(process)
    finally:
        kernel.CloseHandle(job)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("--size", type=int, default=3000)
    parser.add_argument("--runs", type=int, default=3)
    parser.add_argument("--single-cpu", action="store_true")
    parser.add_argument("--limit-mib", type=int, default=0)
    parser.add_argument("--low-memory", action="store_true")
    args = parser.parse_args()
    if min(args.size, args.runs) < 1 or not 0 <= args.limit_mib < 1 << (8 * c.sizeof(c.c_size_t) - 20):
        parser.error("invalid size, run count or job memory limit")
    driver = args.driver.resolve()
    backend = Path(driver.with_name("larc.paths").read_text(encoding="utf8").splitlines()[2])
    version = sp.check_output([backend, "version" if backend.stem.lower() == "zig" else "--version"],
                              text=True, timeout=30).splitlines()[0]
    expected = {"tiny": ["42"], "tasks": [str(args.size - 1)],
                "types": list(map(str, range(args.size)))}
    result = dict(platform=platform.platform(), backend=backend.name, version=version,
                  driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(),
                  size=args.size, runs=args.runs, single_cpu=args.single_cpu,
                  limit_mib=args.limit_mib, low_memory=args.low_memory, cases={})
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name, src in sources(folder, args.size):
            command = [driver, "build", src, "-O0"]
            if args.low_memory:
                command.append("--low-memory")
            samples = []
            warmup = None
            for rep in range(args.runs + 1):
                stats = measure(command, folder, args.single_cpu, args.limit_mib)
                exe = folder / (name + ".exe")
                stats["exe_bytes"] = exe.stat().st_size
                run = sp.run([exe], cwd=folder, capture_output=True, text=True, timeout=60)
                if run.returncode or run.stderr or run.stdout.splitlines() != expected[name]:
                    raise RuntimeError((name, run))
                exe.unlink()
                if rep:
                    samples.append(stats)
                else:
                    warmup = stats
            result["cases"][name] = dict(warmup=warmup, samples=samples,
                                         median={k: median(s[k] for s in samples) for k in samples[0]})
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
