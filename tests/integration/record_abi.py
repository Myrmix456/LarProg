"""Pass flat records by value through separately compiled C and LarProg code."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
source = """
record Pair { x: f32; y: f32; }
record Mixed { x: f64; y: u32; }
record Triple { x: f32; y: f32; z: f32; }
record Wide { x: f64; y: f64; z: f64; }
record Padded { x: byte; y: f64; z: u32; }
record Tiny { x: byte; y: byte; z: byte; }
record Index { glyph: char; count: usize; offset: i64; }

extern "C" task check_pair(p: Pair) -> Pair;
extern "C" task check_mixed(p: Mixed) -> Mixed;
extern "C" task check_triple(p: Triple) -> Triple;
extern "C" task check_wide(p: Wide) -> Wide;
extern "C" task check_padded(p: Padded) -> Padded;
extern "C" task check_tiny(p: Tiny) -> Tiny;
extern "C" task check_index(p: Index) -> Index;
extern "C" task pressure(a: i64, b: i64, c: i64, d: i64, e: i64, f: i64,
                         p: Mixed, tail: f64, last: i64) -> i64;

export "C" task map_pair(p: Pair) -> Pair {
    give Pair(p.y, p.x + f32(1));
}
export "C" task map_mixed(p: Mixed) -> Mixed {
    give Mixed(p.x * 2.0, p.y + u32(3));
}
export "C" task map_triple(p: Triple) -> Triple {
    give Triple(p.z, p.x, p.y);
}
export "C" task map_wide(p: Wide) -> Wide {
    give Wide(p.y, p.z, p.x);
}
export "C" task map_padded(p: Padded) -> Padded {
    give Padded(p.x + byte(1), p.y - 0.25, p.z + u32(7));
}
export "C" task map_tiny(p: Tiny) -> Tiny {
    give Tiny(p.z, p.x, p.y);
}
export "C" task map_index(p: Index) -> Index {
    give Index(p.glyph, p.count - usize(1), p.offset - 5);
}
export "C" task pressured(a: i64, b: i64, c: i64, d: i64, e: i64, f: i64,
                          p: Mixed, tail: f64, last: i64) -> i64 {
    when p.x != 7.25 { give -1; }
    when p.y != u32(4000000000) { give -2; }
    when tail != 8.5 { give -3; }
    when last != 8589934593 { give -4; }
    give a + 2*b + 3*c + 4*d + 5*e + 6*f;
}

task main() -> i64 {
    unsafe {
        bind pair = check_pair(Pair(f32(1.25), f32(-2.5)));
        show pair.x; show pair.y;
        bind mixed = check_mixed(Mixed(3.125, u32(4000000000)));
        show mixed.x; show mixed.y;
        bind triple = check_triple(Triple(f32(1.5), f32(-2.25), f32(3.75)));
        show triple.x; show triple.y; show triple.z;
        bind wide = check_wide(Wide(-11.25, 22.5, 33.75));
        show wide.x; show wide.y; show wide.z;
        bind padded = check_padded(Padded(byte(241), 4.5, u32(3000000000)));
        show padded.x; show padded.y; show padded.z;
        bind tiny = check_tiny(Tiny(byte(130), byte(7), byte(254)));
        show tiny.x; show tiny.y; show tiny.z;
        bind idx = check_index(Index('Ж', usize(4294967301), -4294967300));
        show i64(idx.glyph); show idx.count; show idx.offset;
        show pressure(1, 2, 3, 4, 5, 6, Mixed(7.25, u32(4000000000)), 8.5, 8589934593);
    }
    give 0;
}
"""

# Check fields on the C side both before and after each callback so a pair
# of equal but incorrect conversions cannot cancel out in a round trip.
bridge = """
#include <stdint.h>
#include <stddef.h>
#include <stdlib.h>
typedef struct { float x, y; } Pair;
typedef struct { double x; uint32_t y; } Mixed;
typedef struct { float x, y, z; } Triple;
typedef struct { double x, y, z; } Wide;
typedef struct { uint8_t x; double y; uint32_t z; } Padded;
typedef struct { uint8_t x, y, z; } Tiny;
typedef struct { uint32_t glyph; size_t count; int64_t offset; } Index;

extern Pair map_pair(Pair);
extern Mixed map_mixed(Mixed);
extern Triple map_triple(Triple);
extern Wide map_wide(Wide);
extern Padded map_padded(Padded);
extern Tiny map_tiny(Tiny);
extern Index map_index(Index);
extern int64_t pressured(int64_t, int64_t, int64_t, int64_t, int64_t, int64_t,
                         Mixed, double, int64_t);

Pair check_pair(Pair p) {
    if (p.x != 1.25f || p.y != -2.5f) exit(11);
    Pair r = map_pair(p);
    if (r.x != -2.5f || r.y != 2.25f) exit(12);
    return r;
}
Mixed check_mixed(Mixed p) {
    if (p.x != 3.125 || p.y != 4000000000u) exit(21);
    Mixed r = map_mixed(p);
    if (r.x != 6.25 || r.y != 4000000003u) exit(22);
    return r;
}
Triple check_triple(Triple p) {
    if (p.x != 1.5f || p.y != -2.25f || p.z != 3.75f) exit(31);
    Triple r = map_triple(p);
    if (r.x != 3.75f || r.y != 1.5f || r.z != -2.25f) exit(32);
    return r;
}
Wide check_wide(Wide p) {
    if (p.x != -11.25 || p.y != 22.5 || p.z != 33.75) exit(41);
    Wide r = map_wide(p);
    if (r.x != 22.5 || r.y != 33.75 || r.z != -11.25) exit(42);
    return r;
}
Padded check_padded(Padded p) {
    if (p.x != 241 || p.y != 4.5 || p.z != 3000000000u) exit(51);
    Padded r = map_padded(p);
    if (r.x != 242 || r.y != 4.25 || r.z != 3000000007u) exit(52);
    return r;
}
Tiny check_tiny(Tiny p) {
    if (p.x != 130 || p.y != 7 || p.z != 254) exit(61);
    Tiny r = map_tiny(p);
    if (r.x != 254 || r.y != 130 || r.z != 7) exit(62);
    return r;
}
Index check_index(Index p) {
    if (p.glyph != 1046 || p.count != 4294967301ULL || p.offset != -4294967300LL) exit(71);
    Index r = map_index(p);
    if (r.glyph != 1046 || r.count != 4294967300ULL || r.offset != -4294967305LL) exit(72);
    return r;
}
int64_t pressure(int64_t a, int64_t b, int64_t c, int64_t d, int64_t e, int64_t f,
                 Mixed p, double tail, int64_t last) {
    if (a != 1 || b != 2 || c != 3 || d != 4 || e != 5 || f != 6) exit(81);
    if (p.x != 7.25 || p.y != 4000000000u || tail != 8.5 || last != 8589934593LL) exit(82);
    return pressured(a, b, c, d, e, f, p, tail, last);
}
"""

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    (work / "bridge.c").write_text(bridge, encoding="utf8")
    for opt in ("-O0", "-O3"):
        stem = "records" + opt[2:]
        path = work / (stem + ".larp")
        path.write_text(source, encoding="utf8")
        sp.run([larc, "build", path, "--compiler=larprog", "--link", "bridge.c", opt],
               cwd=work, check=True, timeout=120)
        exe = work / (stem + (".exe" if sys.platform == "win32" else ""))
        out = sp.check_output([exe], cwd=work, timeout=10).decode().splitlines()
        assert out == ["-2.5", "2.25", "6.25", "4000000003",
                       "3.75", "1.5", "-2.25", "22.5", "33.75", "-11.25",
                       "242", "4.25", "3000000007", "254", "130", "7",
                       "1046", "4294967300", "-4294967305", "91"], (opt, out)

    invalid = work / "invalid.larp"
    for field in ("bool", "text", "Inner"):
        records = "record Inner { x: i64; }\nrecord Bad { x: i64; y: " + field + "; }\n"
        for signature, error in (("bad(p: Bad) -> i64", b"E384"), ("bad() -> Bad", b"E383")):
            invalid.write_text(records + 'extern "C" task ' + signature + ";\n", encoding="utf8")
            p = sp.run([larc, "check", invalid, "--lib", "--compiler=larprog"], cwd=work,
                       capture_output=True, timeout=20)
            assert p.returncode == 1 and error in p.stderr, (field, signature, p)
