"""Verify native execution and loader dependencies without the C runtime."""
from pathlib import Path
import platform
import shutil
import struct
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()
windows = sys.platform == "win32"


def inspect_image(path, arm=False, riscv=False):
    data = path.read_bytes()
    if data.startswith(b"\x7fELF"):
        assert data[4:6] == b"\x02\x01"
        assert struct.unpack_from("<H", data, 18)[0] == (243 if riscv else 183 if arm else 62)
        start, = struct.unpack_from("<Q", data, 32)
        size, count = struct.unpack_from("<HH", data, 54)
        kinds = {struct.unpack_from("<I", data, start + size*i)[0] for i in range(count)}
        assert 1 in kinds and not kinds.intersection({2, 3}), kinds  # no DYNAMIC or INTERP
        entry, = struct.unpack_from("<Q", data, 24)
        headers = [struct.unpack_from("<IIQQQQQQ", data, start + size*i) for i in range(count)]
        assert any(h[0] == 1 and h[1] & 1 and h[3] <= entry < h[3] + h[5] for h in headers)
        return
    assert not riscv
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
    emulator = shutil.which("qemu-riscv64")
    if "--cross" in sys.argv or (emulator and shutil.which("ld.lld")):
        image = work / "rv"
        rv = work / "rv.larp"
        for opt in ("-O0", "-O3"):
            rv.write_text('task main() -> i64 { show "🌍"; show -9223372036854775807 - 1; give 37; }',
                          encoding="utf8")
            run(larc, "build", rv, "--freestanding", "--target", "riscv64-linux", opt)
            inspect_image(image, riscv=True)
            if emulator:
                result = run(emulator, image, status=37)
                assert result.stdout == "🌍\n-9223372036854775808\n".encode() and not result.stderr
        if emulator:
            rv.write_text("task main() -> i64 { bind n = 0; give 42 / n; }")
            run(larc, "build", rv, "--freestanding", "--target", "riscv64-linux", "-O2")
            assert b"division" in run(emulator, image, status=2).stderr
        print("LP-COVERAGE riscv-link passed")
        print("LP-COVERAGE riscv-runtime", "passed" if emulator else "skipped-no-qemu")
    else:
        print("LP-COVERAGE riscv-link skipped-no-cross-toolchain")
        print("LP-COVERAGE riscv-runtime skipped-no-cross-toolchain")
    print("LP-COVERAGE cross-images", "passed" if "--cross" in sys.argv else "skipped-no-zig")
    if "--cross" in sys.argv:
        other = "x86_64-linux" if windows else "x86_64-windows"
        run(larc, "build", example, "--freestanding", "--target", other, "-O2")
        image = work / ("freestanding" if windows else "freestanding.exe")
        inspect_image(image)
        run(larc, "build", example, "--freestanding", "--target", "aarch64-linux", "-O2")
        inspect_image(work / "freestanding", arm=True)

    for opt in ("-O0", "-O3"):
        run(larc, "build", example, "--freestanding", opt, "--emit-ir")
        ir = (work/"freestanding.ll").read_text(encoding="utf8")
        assert ir.startswith("; LarProg freestanding\n") and "define i32 @lp_start()" in ir
        for symbol in ("@main(", "@lp_mark(", "@lp_reset(", "@lp_set_args(", "@lp_set_process_args(",
                       "@lp_buffer(", "@lp_input(", "@lp_concat(", "@lp_read("):
            assert symbol not in ir, symbol
        inspect_image(program, arm=platform.machine().lower() in ("aarch64", "arm64"))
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
    src.write_text('const Label = "Lar" + "Prog"; '
                   'task twice[T](x:T) -> T { give x + x; } '
                   'task main() -> i64 { show Label; show twice[i64](21); give 0; }')
    assert run(larc, "run", src, "--compiler=larprog", "--freestanding").stdout == b"LarProg\n42\n"
    assert run(larc, "run", example, "--compiler=c", "--freestanding").stdout == b"LarProg\n42\n"
    for code, error in [
        ("bind a = heap(2); give 0;", b"E388"),
        ("give read();", b"E389"),
        ("show input(); give 0;", b"E389"),
        ('show "a" + "b"; give 0;', b"E390"),
        ('bind s = "hello"; show s[1:]; give 0;', b"E390"),
        ("bind a = arena(1); give 0;", b"E388"),
    ]:
        body(code)
        for command in ("check", "build", "run"):
            assert error in run(larc, command, src, "--freestanding", status=1).stderr
    for command in ("check", "build", "run"):
        assert b"E387" in run(larc, command, root/"examples/ffi.larp", "--freestanding", status=1).stderr
    for flags in (["--emit-obj"], ["--link", root/"examples/ffi.c"]):
        run(larc, "build", example, "--freestanding", *flags, status=1)
    run(larc, "run", example, "--freestanding", "--", "arg", status=1)
    assert not list(work.glob(".larc-*"))
