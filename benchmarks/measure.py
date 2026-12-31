"""One fresh child per sample. Read the OS high-water mark, never a polling estimate."""
import os
import subprocess as sp
import tempfile
import threading
import time

if os.name == "nt":
    import ctypes as ct
    from ctypes import wintypes as wt

    class Counters(ct.Structure):
        _fields_ = [("cb", wt.DWORD), ("faults", wt.DWORD)] + [
            (field, ct.c_size_t) for field in
            "peak rss paged_peak paged nonpaged_peak nonpaged swap swap_peak".split()
        ]

    memory = ct.WinDLL("psapi", use_last_error=True).GetProcessMemoryInfo
    memory.argtypes = [wt.HANDLE, ct.POINTER(Counters), wt.DWORD]
    times = ct.WinDLL("kernel32", use_last_error=True).GetProcessTimes
    times.argtypes = [wt.HANDLE] + [ct.POINTER(ct.c_uint64)] * 4


def measure(command, data, cwd, timeout=60):
    # Files avoid a pipe deadlock while waiting with wait4. The child sees
    # identical stdin and stdout on Windows and Linux.
    with tempfile.TemporaryFile() as inp, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        inp.write(data)
        inp.seek(0)
        start = time.perf_counter_ns()
        with sp.Popen(command, cwd=cwd, stdin=inp, stdout=out, stderr=err) as child:
            if os.name == "nt":
                try:
                    child.wait(timeout=timeout)
                except sp.TimeoutExpired:
                    # Popen.__exit__ otherwise waits forever for a hung sample.
                    child.kill()
                    child.wait()
                    raise
                elapsed = time.perf_counter_ns() - start
                counters = Counters()
                ticks = [ct.c_uint64() for _ in range(4)]
                handle = int(child._handle)
                if not memory(handle, ct.byref(counters), ct.sizeof(counters)):
                    raise ct.WinError(ct.get_last_error())
                if not times(handle, *(ct.byref(t) for t in ticks)):
                    raise ct.WinError(ct.get_last_error())
                rss = counters.peak
                cpu_ms = (ticks[2].value + ticks[3].value) / 10000
            else:
                guard = threading.Timer(timeout, child.kill)
                guard.start()
                try:
                    _, status, usage = os.wait4(child.pid, 0)
                    elapsed = time.perf_counter_ns() - start
                    child.returncode = os.waitstatus_to_exitcode(status)
                finally:
                    guard.cancel()
                rss = usage.ru_maxrss * (1 if os.uname().sysname == "Darwin" else 1024)
                cpu_ms = (usage.ru_utime + usage.ru_stime) * 1000
            out.seek(0)
            err.seek(0)
            stdout, stderr = out.read(), err.read()
            if child.returncode:
                raise sp.CalledProcessError(child.returncode, command, stdout, stderr)
            return stdout, stderr, {"wall_ms": elapsed / 1e6, "cpu_ms": cpu_ms, "peak_bytes": rss}
