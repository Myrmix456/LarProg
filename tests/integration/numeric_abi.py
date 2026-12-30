"""Self-hosted numeric operations, record receivers and the native C ABI."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
source = """
record Pixel { r: byte; weight: f64; col: u32; }
task scaled(p: Pixel, by: f64) -> f64 { give p.weight * by; }
task twice[T](x: T) -> T { give x + x; }
extern "C" task adjust(p: *Pixel, delta: f32, factor: f64) -> f64;
extern "C" task bump(ptr: *void) -> void;
export "C" task half(f: f32) -> f32 { give f / f32(2); }
task main() -> i64 {
    show 1.25 + 2.5;
    show -f32(1.5);
    show twice[f64](0.125);
    show f32(7) / f32(2);
    show i64(-3.75);
    show usize(-1);
    show u8(255) + byte(2);
    show u32(-1) / u32(2);
    show u32(-1) > u32(1);
    show 'Ж';
    show char(128161);
    vary pixels = heap[Pixel](3);
    pixels[2] <- Pixel(u8(9), 2.25, u32(7));
    vary p = pixels[2];
    show p.scaled(2.0);
    vary x = f32(2.0);
    unsafe {
        show adjust(&p, x, 3.0);
        bump(&x);
        bind ref = &x;
        *ref <- *ref + f32(1.0);
    }
    show x;
    show p.col;
    show p.weight;
    show pixels[2].weight;
    give 0;
}
"""
bridge = """
#include <stdint.h>
typedef struct { uint8_t r; double weight; uint32_t col; } Pixel;
extern float half(float);
double adjust(Pixel *p, float delta, double factor) {
    p->weight += half(delta);
    p->col += p->r;
    return p->weight * factor;
}
void bump(void *p) { *(float *)p += 2.5f; }
"""
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    (work / "bridge.c").write_text(bridge, encoding="utf8")
    for opt in ("-O0", "-O3"):
        stem = "numbers" + opt[2:]
        path = work / (stem + ".larp")
        path.write_text(source, encoding="utf8")
        sp.run([larc, "build", path, "--link", "bridge.c", opt, "--emit-ir"],
               cwd=work, check=True, timeout=120)
        ir = path.with_suffix(".ll").read_text(encoding="utf8")
        assert "fmul double" in ir and "fdiv float" in ir and "udiv i32" in ir
        out = sp.check_output([work / (stem + (".exe" if sys.platform == "win32" else ""))],
                              cwd=work, timeout=10).decode().splitlines()
        assert out == ["3.75", "-1.5", "0.25", "3.5", "-3", str(2**64 - 1),
                       "1", "2147483647", "1", "Ж", "💡", "4.5", "9.75",
                       "5.5", "16", "3.25", "2.25"], out
    for bad in ("show 2 + 0.5;", "show u32(1) + u8(1);",
                "show f32(3) % f32(2);", "show 'ab';",
                "vary x = 1; unsafe { bind p: *f64 = &x; }"):
        path.write_text("task main() -> i64 { " + bad + " give 0; }", encoding="utf8")
        p = sp.run([larc, "check", path], cwd=work, capture_output=True, timeout=20)
        assert p.returncode == 1 and b": E" in p.stderr, (bad, p)
    path.write_text("task main() -> i64 { show 1.0; give 0; }", encoding="utf8")
    p = sp.run([larc, "check", path, "--freestanding"], cwd=work, capture_output=True, timeout=20)
    assert p.returncode == 1 and b"E428" in p.stderr, p
