"""Exercise both directions of the C ABI, including arguments on the stack."""
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
arm = platform.machine().lower() in ("aarch64", "arm64")
source = """
extern "C" task probe(p: *i64, a: c_int, b: i64, c: i64, d: i64, e: i64,
                      f: i64, g: i64, h: c_int, label: text, last: i64) -> c_int;

export "C" task callback(a: i64, b: i64, c: i64, d: i64, e: i64, f: i64,
                         g: i64, h: c_int, i: c_int, j: i64) -> c_int {
    when j != 4294967313 { give 0; }
    give a + 2*b + 3*c + 4*d + 5*e + 6*f + 7*g + 8*h + 9*i;
}

task main() -> i64 {
    vary x = 4294967297;
    unsafe {
        show probe(&x, -23, 2, 3, 4, 5, 6, 7, -99, "arm", 8589934593);
    }
    show x;
    give 0;
}
"""
bridge = """
#include <stdint.h>
#include <string.h>
extern int callback(int64_t, int64_t, int64_t, int64_t, int64_t, int64_t,
                    int64_t, int, int, int64_t);
int probe(int64_t *p, int a, int64_t b, int64_t c, int64_t d, int64_t e,
          int64_t f, int64_t g, int h, const char *label, int64_t last) {
#if defined(__aarch64__)
    uintptr_t sp;
    __asm__ volatile("mov %0, sp" : "=r"(sp));
    if (sp & 15) return 1;
#endif
    if (*p != 4294967297LL || a != -23 || b != 2 || c != 3 || d != 4 ||
        e != 5 || f != 6 || g != 7 || h != -99 || strcmp(label, "arm") ||
        last != 8589934593LL) return 2;
    *p += last;
    return callback(1,2,3,4,5,6,7,-8,-19,4294967313LL);
}
"""
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    (work / "probe.c").write_text(bridge, encoding="utf8")
    for compiler in ("c", "larprog"):
        for opt in ("-O0", "-O3"):
            stem = "bridge_" + compiler + opt[1:]
            (work / (stem + ".larp")).write_text(source, encoding="utf8")
            args = [larc, "build", stem + ".larp", "--compiler=" + compiler,
                    "--link", "probe.c", opt]
            if arm:
                args.extend(["--target", "aarch64-linux"])
            result = subprocess.run(args, cwd=work, text=True, capture_output=True, timeout=120)
            assert result.returncode == 0, (args, result.stderr)
            image = work / (stem + ".exe" if sys.platform == "win32" else stem)
            out = subprocess.check_output([image], cwd=work, text=True, timeout=10)
            assert out == "-95\n12884901890\n", (args, out)
            if arm:
                elf = (work / stem).read_bytes()
                assert elf[:6] == b"\x7fELF\x02\x01" and elf[18:20] == b"\xb7\x00"
