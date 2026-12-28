"""Profiling must not contaminate IR, formatting or program output."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()
source = root / "examples/generics.larp"


def run(mode, *flags, status=0):
    p = sp.run([larc, mode, source, *flags], capture_output=True, cwd=work, timeout=120)
    assert p.returncode == status, (mode, flags, p.stderr)
    return p


with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch)
    for mode in ("fmt", "check", "run"):
        flags = ("--emit-ir",) if mode == "run" else ()
        plain = run(mode, *flags)
        assert not plain.stderr, plain
        if mode == "run":
            ir = (work / "generics.ll").read_bytes()
        measured = run(mode, "--profile", *flags)
        assert plain.stdout == measured.stdout
        lines = measured.stderr.splitlines()
        assert lines and all(line.startswith(b"larc-profile-v1 ") for line in lines), lines
        assert all(line.split()[-1].isdigit() for line in lines)
        if mode == "run":
            assert ir == (work / "generics.ll").read_bytes()
    assert b"--profile" in run("check", "--compiler=c", "--profile", status=1).stderr
