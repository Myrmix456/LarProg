"""Inspect real foreign object formats and native optimization behavior."""
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "kernel.larp"

    def compile(*args, error=None):
        p = sp.run([larc, "build", src, *args], cwd=work, text=True,
                   capture_output=True, timeout=160)
        if error:
            assert p.returncode and error in p.stderr, (args, p)
        else:
            assert not p.returncode, (args, p)

    src.write_text('export "C" task twice(n: i64) -> i64 { give n * 2; }\n'
                   'export "C" task mix(x: i64, y: i64) -> i64 { '
                   'give ((~x & y) | (x << y)) ^ (x >> y); }')
    for target, magic in {
        "wasm32-freestanding": b"\x00asm",
        "x86_64-macos": b"\xcf\xfa\xed\xfe\x07\x00\x00\x01",
        "aarch64-macos": b"\xcf\xfa\xed\xfe\x0c\x00\x00\x01",
        "aarch64-ios": b"\xcf\xfa\xed\xfe\x0c\x00\x00\x01",
        "aarch64-windows": b"\x64\xaa",
        "riscv64-linux": b"\x7fELF",
        "aarch64-linux-android": b"\x7fELF",
    }.items():
        compile("--emit-obj", "--target", target, "-O2")
        obj = src.with_suffix(".obj" if target.endswith("windows") else ".o")
        data = obj.read_bytes()
        assert data.startswith(magic), (target, data[:16])
        if magic == b"\x7fELF":
            assert int.from_bytes(data[18:20], "little") == (243 if target.startswith("riscv") else 183)
        obj.unlink()
    backend = (larc.parent / "larc.paths").read_text(encoding="utf8").splitlines()[2]
    if "zig" in Path(backend).stem or shutil.which("wasm-ld"):
        for opt in ("-O0", "-O3"):
            compile("--target", "wasm32-freestanding", opt)
            assert src.with_suffix(".wasm").read_bytes()[:4] == b"\0asm"
            if not shutil.which("node"):
                continue
            sp.run(["node", "-e", """
const mod = new WebAssembly.Module(require('fs').readFileSync('kernel.wasm'));
if (WebAssembly.Module.imports(mod).length) process.exit(1);
const {twice, mix} = new WebAssembly.Instance(mod).exports;
if (twice(21n) !== 42n) process.exit(2);
let state = 17n;
function next() {
    state = BigInt.asIntN(64, state * 6364136223846793005n + 1442695040888963407n);
    return state;
}
for (let i = 0; i < 10000; i++) {
    const x = next(), y = i < 257 ? BigInt(i - 128) : next(), k = y & 63n;
    const expected = BigInt.asIntN(64, ((~x & y) | (x << k)) ^ (x >> k));
    if (mix(x, y) !== expected) throw Error([i, x, y, expected, mix(x, y)].join(' '));
}
"""], cwd=work, check=True, timeout=30)
        print("LP-COVERAGE wasm-link passed")
        print("LP-COVERAGE wasm-runtime", "passed" if shutil.which("node") else "skipped-no-node")
    else:
        print("LP-COVERAGE wasm-link skipped-no-linker")
        print("LP-COVERAGE wasm-runtime skipped-no-linker")
    compile("--target", "riscv64-linux", error="--emit-obj")
    src.write_text('record P { x:i64; } export "C" task bad(p:P) -> i64 { give p.x; }')
    compile("--emit-obj", "--target", "aarch64-macos", error="E433")
    src.write_text("""
task at(i: u8) -> i64 {
    bind a = [11, 12, 13, 14];
    give a[i64(i) % 4];
}
task main() -> i64 {
    vary xs = heap(1027);
    vary i = 0;
    cycle i <= 1026 { xs[i] <- i * 2; i <- 1 + i; }
    show xs[1026] + at(u8(6));
    give 0;
}
""")
    compile("--emit-ir", "-O3", "--cpu=native")
    ir = src.with_suffix(".ll").read_text()
    assert "<4 x i64>" in ir
    # The array subscript is proven, the heap write and read remain guarded.
    assert ir.count("call void @lp_bounds") == 2, ir
    exe = src.with_suffix(".exe" if sys.platform == "win32" else "")
    assert sp.check_output([exe], cwd=work, text=True, timeout=20).strip() == "2065"
    compile("--cpu=native", "--incremental", error="fresh object")
    compile("--low-memory", "--emit-obj", error="requires an executable")
    compile("--low-memory", "--lto", error="does not support LTO")
    if sys.platform == "win32" and Path(backend).stem.lower() == "zig":
        compile("--low-memory", "--link", "test.c", error="precompiled link inputs")
        exe.unlink()
        src.with_suffix(".ll").unlink()
        compile("--low-memory", "--emit-ir", "-O3", "--cpu=native")
        assert src.with_suffix(".ll").read_text() == ir
        assert sp.check_output([exe], cwd=work, text=True, timeout=20).strip() == "2065"
        nested = Path(__file__).resolve().parents[2] / "benchmarks/fork_join.larp"
        for hit in ("miss", "hit"):
            p = sp.run([larc, "run", nested, "--low-memory", "--incremental", "--profile"],
                       input="5\n", capture_output=True, cwd=work, text=True, timeout=160)
            assert (p.returncode, p.stdout) == (0, "5\n"), p
            assert "object_cache_" + hit in p.stderr and "frontend_cache_" + hit in p.stderr, p
            assert not list(work.glob(".larc-*"))
    else:
        compile("--low-memory", error="requires Windows and Zig")
    compile("--pgo-generate", "--pgo-use", "merged.profdata", error="one PGO")
    src.write_text("task main() -> i64 { bind a = [1,2,3]; show a[read() % 3]; give 0; }")
    compile("--emit-ir", "-O3")
    assert "call void @lp_bounds" in src.with_suffix(".ll").read_text()
    assert sp.run([exe], cwd=work, input=b"-1\n", capture_output=True, timeout=20).returncode
