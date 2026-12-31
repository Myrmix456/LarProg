"""Exercise the native canvas without showing a desktop window."""
import ctypes.util
import os
from pathlib import Path
import subprocess
import sys
import tempfile

program = '''
use std.gui;
task main() -> i64 {
    match gui::open("LP", 0, 8) {
        Ok(opened) { give 2; }
        Err(msg) { show msg; }
    }
    match gui::open("LP", 8, 8) {
        Ok(ready) {
            show gui::rect(1, 1, 2, 2, 123);
            show gui::pixel(1, 1);
            show gui::pixel(0, 0);
            show gui::rect(7, 7, 2, 2, 1);
            show gui::close();
            show gui::pixel(0, 0);
            give 0;
        }
        Err(reason) { show reason; give 1; }
    }
}
'''

larc = Path(sys.argv[1]).resolve()
available = os.name == "nt" or ctypes.util.find_library("SDL2-2.0")
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "canvas.larp"
    src.write_text(program, encoding="utf8")
    for mode in ("c", "larprog"):
        p = subprocess.run([larc, "run", src, f"--compiler={mode}"], cwd=work,
                           env=dict(os.environ, SDL_VIDEODRIVER="dummy"),
                           text=True, capture_output=True, timeout=120)
        expected = ["gui: invalid width"]
        if available:
            expected += ["1", "123", "0", "0", "1", "-1"]
        else:
            expected += ["gui: cannot open window"]
        assert p.returncode == (0 if available else 1), (mode, p)
        assert p.stdout.splitlines() == expected, (mode, p)
    print("LP-COVERAGE window", "passed" if available else "skipped-no-sdl2")
