"""Verify native execution and loader dependencies without the C runtime."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()
windows = sys.platform == "win32"


def inspect_image(path):
    data = path.read_bytes()
    if data.startswith(b"\x7fELF"):
        assert data[4:6] == b"\x02\x01"
        assert struct.unpack_from("<H", data, 18)[0] == 62
        start, = struct.unpack_from("<Q", data, 32)
        size, count = struct.unpack_from("<HH", data, 54)
        kinds = {struct.unpack_from("<I", data, start + size*i)[0] for i in range(count)}
        assert 1 in kinds and not kinds.intersection({2, 3}), kinds  # no DYNAMIC or INTERP
        return
    assert data.startswith(b"MZ")
    pe, = struct.unpack_from("<I", data, 60)
    assert data[pe:pe+6] == b"PE\0\0\x64\x86"
    sections, = struct.unpack_from("<H", data, pe+6)
    optional, = struct.unpack_from("<H", data, pe+20)

    def offset(rva):
        for i in range(sections):
            pos = pe + 24 + optional + i*40
            base, size, raw = struct.unpack_from("<III", data, pos+12)
            if base <= rva < base+size:
                return raw + rva - base
        raise AssertionError(rva)

    imports, = struct.unpack_from("<I", data, pe+24+120)
    pos = offset(imports)
    names = []
    while any(data[pos:pos+20]):
        name, = struct.unpack_from("<I", data, pos+12)
        names.append(data[offset(name):].split(b"\0", 1)[0].lower())
        pos += 20
    assert names == [b"kernel32.dll"], names


def run(*args, status=0):
    p = subprocess.run(args, cwd=work, capture_output=True, timeout=120)
    assert p.returncode == status, (args, p.returncode, p.stdout, p.stderr)
    return p


with tempfile.TemporaryDirectory(dir=".") as tmp:
    work = Path(tmp).resolve()
    example = root / "examples/freestanding.larp"
    program = work / ("freestanding.exe" if windows else "freestanding")
    if "--cross" in sys.argv:
        other = "x86_64-linux" if windows else "x86_64-windows"
        run(larc, "build", example, "--freestanding", "--target", other, "-O2")
        image = work / ("freestanding" if windows else "freestanding.exe")
        inspect_image(image)

    for opt in ("-O0", "-O3"):
        run(larc, "build", example, "--freestanding", opt)
        inspect_image(program)
        assert run(program).stdout == b"LarProg\n42\n"

    src = work / "case.larp"

    def body(code):
        src.write_text("task main() -> i64 { " + code + " }", encoding="utf8")

    body('show -9223372036854775807 - 1; show 0; give 37;')
    assert run(larc, "run", src, "--freestanding", status=37).stdout == b"-9223372036854775808\n0\n"
    body('bind s = "\U0001f30d!"; show bytes(s); show len(s); show s[0]; show s == "\U0001f30d!"; show s != "x"; give 0;')
    assert run(larc, "run", src, "--freestanding", "-O3").stdout == b"5\n2\n127757\n1\n1\n"
    for code, error in [
        ('bind s = "x"; give s[1];', b"text index out of bounds"),
        ("bind xs = [1,2]; bind i = 2; give xs[i];", b"bounds"),
        ("bind xs = [1,2]; bind i = 3; give len(xs[:i]);", b"bounds"),
        ("bind n = 0; give 42 / n;", b"division"),
    ]:
        body(code)
        assert error in run(larc, "run", src, "--freestanding", "-O2", status=2).stderr
    for code, error in [
        ("bind a = heap(2); give 0;", b"E388"),
        ("give read();", b"E389"),
        ("show input(); give 0;", b"E389"),
        ('show "a" + "b"; give 0;', b"E390"),
    ]:
        body(code)
        assert error in run(larc, "check", src, "--freestanding", status=1).stderr
    assert b"E387" in run(larc, "check", root/"examples/ffi.larp", "--freestanding", status=1).stderr
