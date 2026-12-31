"""Either run on a real OpenCL GPU or report an explicit CPU fallback."""
from pathlib import Path
import os
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
source = Path(__file__).resolve().parents[2] / "examples/gpu.larp"
with tempfile.TemporaryDirectory(dir=".") as scratch:
    for mode in ("c", "larprog"):
        result = sp.run([larc, "run", source, "--compiler=" + mode, "-O2"],
                        cwd=scratch, capture_output=True, text=True, timeout=160)
        assert not result.returncode, result
        lines = result.stdout.splitlines()
        assert lines[0] in ("OpenCL GPU", "CPU"), lines
        assert lines[1:] == ["16", "-19", "42", "12"], lines
        print("LP-COVERAGE opencl-" + mode, "passed" if lines[0] == "OpenCL GPU" else "cpu-fallback")
    fallback = sp.run([larc, "run", source, "-O3"], cwd=scratch, capture_output=True,
                      env=dict(os.environ, LARPROG_DISABLE_GPU="1"), text=True, timeout=120)
    assert not fallback.returncode and fallback.stdout.splitlines() == ["CPU", "16", "-19", "42", "12"], fallback
