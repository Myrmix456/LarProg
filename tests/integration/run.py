from pathlib import Path
import subprocess as sp
import sys, tempfile, os

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()

def run(*args, stdin="", status=0):
    p = sp.run([larc, *args], input=stdin, encoding='utf8', capture_output=True, timeout=300)
    if p.returncode != status:
        raise RuntimeError((args, p.returncode, p.stdout, p.stderr))
    return p

with tempfile.TemporaryDirectory(dir=".") as d:
    os.chdir(Path(d).resolve())
    try:
        for folder in ("negative", "memory"):
            for f in (root/"tests"/folder).glob("*.larp"):
                err = run("check", f, status=1).stderr
                assert f.stem in err and "hint:" in err and "^" in err, err
        assert run("run", root/"examples/records.larp").stdout == "10\n3\n"
        divisors = (2, 3, 7, 8, 31, 33, 65521, 1000000007, 2147483647, 2147483648)
        values = [-(1 << 63), -19, -1, 0, 1, (1 << 63) - 1]
        for d in divisors:
            for boundary in (d, 2 * d, d * (d + 1)):
                values.extend((boundary - 1, boundary, boundary + 1))
        checks = "".join(f"show x % {d};\n" for d in divisors)
        Path("remainders.larp").write_text(
            "task main() -> i64 { vary i = read(); cycle i > 0 { bind x = read();\n"
            + checks + "i <- i - 1; } give 0; }")
        payload = "".join(f"{n}\n" for n in [len(values), *values])
        expected = [(abs(x) % d) * (-1 if x < 0 else 1) for x in values for d in divisors]
        for opt in ("-O0", "-O3"):
            out = run("run", "remainders.larp", opt, stdin=payload)
            assert list(map(int, out.stdout.split())) == expected
        Path("wrap.larp").write_text(
            "task main() -> i64 { vary n = read(); cycle n > 0 { bind x = read(); "
            "bind d = read(); show x % d; n <- n - 1; } give 0; }")
        pairs = [(x, d) for x in values for d in (1, 2, 8, 17, -8, 1 << 62, -(1 << 63))]
        inputs = f"{len(pairs)}\n" + "".join(f"{x}\n{d}\n" for x, d in pairs)
        for opt in ("-O0", "-O3"):
            out = run("run", "wrap.larp", opt, stdin=inputs)
            assert list(map(int, out.stdout.split())) == [
                (abs(x) % abs(d)) * (-1 if x < 0 else 1) for x, d in pairs]
        for x, d in ((7, 0), (-(1 << 63), -1)):
            err = run("run", "wrap.larp", "-O3", stdin=f"1\n{x}\n{d}\n", status=2)
            assert "invalid division" in err.stderr
        arrays = root/"examples/arrays.larp"
        assert run("run", arrays, "-O2", stdin="1\n").stdout == "15\n4\n"
        assert "bounds" in run("run", arrays, stdin="-1\n", status=2).stderr
        for index in (-1, 2):
            assert "index out of bounds" in run("run", arrays, "-O3", stdin=f"{index}\n", status=2).stderr
        slices = root/"examples/slices.larp"
        assert run("run", slices, "-O3", stdin="3\n").stdout == "12\n1\n0\n13\n"
        assert "bounds" in run("run", slices, stdin="5\n", status=2).stderr
        assert run("run", root/"examples/text.larp", "-O2", stdin="LP\n").stdout == 'Привет, LP\n3\n7\n127757\n🌍\n1\n0\na\t"b"\n'
        assert run("run", root/"examples/memory.larp", "-O2").stdout == "40\n0\n42\n"
        Path("unicode.larp").write_text(
            "task main() -> i64 { bind s = input(); show len(s); show s[read()]; give 0; }")
        for value, index in [("", 0), ("abc", -1), ("abc", 3), ("🌍a", 2)]:
            p = run("run", "unicode.larp", "-O3", stdin=f"{value}\n{index}\n", status=2)
            assert "text index out of bounds" in p.stderr
        Path("lines.larp").write_text("""task main() -> i64 {
            vary i = 0;
            cycle i < 2 {
                bind line = input();
                show len(line);
                show bytes(line);
                show line[0];
                i <- i + 1;
            }
            vary next = input();
            next <- input();
            show len(next);
            show next[0];
            give 0;
        }""")
        lines = run("run", "lines.larp", "-O3", stdin="ab\n🌍\nx\nabc\n")
        assert lines.stdout == "2\n2\n97\n1\n4\n127757\n3\n97\n"
        assert run("run", root/"examples/generics.larp", "-O2").stdout == "score\n42\nLP\n1\n"
        assert run("run", root/"examples/allocator.larp", "-O3").stdout == "17\n0\n42\n"
        assert run("run", root/"examples/edit.larp", "-O2").stdout == "10\n4\n2\nLP!\n"
        assert run("run", root/"examples/choice.larp", "-O2").stdout == "1\n0\n2\n"
        assert run("run", root/"examples/match.larp", "-O2").stdout == "42\nLarProg\n1\nclosed\n"
        result = root/"examples/result.larp"
        assert run("run", result, stdin="2\n").stdout == "1\ndone\n"
        assert run("run", result, "-O3", stdin="0\n").stdout == "division by zero\ndone\n"
        modules = root/"examples/modules/main.larp"
        run("check", modules.parent/"ratio.larp", "--lib")
        run("check", modules.parent/"core/model.larp", "--lib")
        assert "E313" in run("check", modules.parent/"ratio.larp", status=1).stderr
        assert run("run", modules, stdin="0\n").stdout == "zero denominator\n"
        formatted = run("fmt", modules).stdout
        assert formatted.startswith("use core.model as data;") and "task compute" not in formatted
        assert run("run", root/"examples/constants.larp", "-O0", "--emit-ir").stdout == "LarProg\n42\n"
        const_ir = Path("constants.ll").read_text()
        assert "call ptr @lp_concat" not in const_ir and " mul i64 " not in const_ir
        ffi = root/"examples/ffi.larp"
        assert run("run", ffi, "--link", root/"examples/ffi.c", "-O2").stdout == "7\n-42\n42\n"
        Path("invalid.larp").write_text("extern task unsupported(x: [i64; 2]) -> i64;")
        assert "E384" in run("check", "invalid.larp", "--lib", status=1).stderr
        os.environ["LARPROG_TEST_ENV"] = "present"
        platform = run("run", root/"tests/integration/platform.larp")
        assert platform.stdout == "1\n1\n1\n4\nsize failed\n", platform
        assert Path("sample.txt").read_bytes() == b"abc!"
        args = ["", "-O2", "--", "a b", 'a"b', "end\\", *map(str, range(40))]
        p = run("run", root/"tests/integration/args.larp", "--", *args)
        error = "argument out of range\n"
        assert p.stdout == error + "".join(a + "\n" for a in args) + error, p
        source = root/"examples/source.larp"
        assert run("run", source, "--", "sample.txt").stdout == "abc!\n"
        run("build", source, "-O2")
        reader = Path("source.exe" if os.name == "nt" else "source").resolve()
        def read_source(params, status, output):
            p = sp.run([reader, *params], capture_output=True, encoding="utf8", timeout=10)
            assert (p.returncode, p.stdout) == (status, output + "\n"), p
        read_source([], 1, "usage: source FILE")
        read_source(["missing.txt"], 1, "read failed")
        sample = Path("input file.txt")
        for data in ("", "a" * 4096, "a" * 4095 + "🌍" + "ї" * 4096):
            sample.write_bytes(data.encode())
            read_source([sample], 0, data)
        for invalid in (b"a\0b", b"\xc0\x80", b"\xed\xa0\x80", b"\xf0\x9f"):
            sample.write_bytes(invalid)
            read_source([sample], 1, "invalid UTF-8 text")
        Path("invalid.larp").write_text('extern "C" task foreign_text() -> text;')
        assert "E383" in run("check", "invalid.larp", "--lib", status=1).stderr
        Path("invalid.larp").write_text('extern "C" task lp_arg(i: c_int, s: *i64) -> text;')
        assert "E382" in run("check", "invalid.larp", "--lib", status=1).stderr
        run("build", root/"examples/stdlib.larp", "-O2")
        program = Path("stdlib.exe" if os.name == "nt" else "stdlib").resolve()
        for value, expected in [("+40", "42"), ("9223372036854775807", "42"),
                                ("-9223372036854775808", "2"), ("-9223372036854775809", "overflow"),
                                ("9223372036854775808", "overflow"), ("-", "missing digits"),
                                ("", "empty number"), ("12x", "invalid digit")]:
            p = sp.run([program], input=value+"\n", text=True, capture_output=True, check=True, timeout=10)
            assert p.stdout == expected+"\n", (value, p)
        for opt in ("-O0", "-O1", "-O2", "-O3", "-Os"):
            typed = run("run", root/"examples/typed_memory.larp", opt)
            assert typed.stdout == "name\n7\nend\n42\n0\n2\n", typed
            assert run("run", modules, opt, stdin="2\n").stdout == "score\n43\n"
            assert run("run", root/"examples/warehouse.larp", opt).stdout == "empty\nLP\n42\n0\n"
            assert run("run", root/"examples/branches.larp", opt).stdout == "42\n43\n"
            assert run("run", root/"examples/catalog.larp", opt).stdout == "LP ALP B\n62\n"
            p = run("run", root/"tests/integration/abi.larp", opt, stdin="20\n")
            assert p.stdout == "41\n41\n720\n-3\n-2\n-9223372036854775808\n1\n", p
        f = root/"examples/main.larp"
        run("build", f, "--emit-ir", "--emit-asm", "-O2")
        assert Path("main.ll").stat().st_size and Path("main.s").stat().st_size
        assert sp.check_output(["./main.exe" if os.name=="nt" else "./main"], text=True)=="LarProg\n37\n"
        tmp = Path("test file.lar")
        tmp.write_text(run("fmt", f).stdout)
        assert run("fmt", tmp).stdout == tmp.read_text()
        tmp.write_text("task main() -> i64 { give 1 / read(); }")
        assert "division" in run("run", tmp, "-O3", stdin="0\n", status=2).stderr
        assert "input" in run("run", tmp, stdin="9223372036854775808\n", status=2).stderr
        ranges = """
task pair(a: mut []i64, b: mut []i64) -> i64 {
    a[0] <- 7;
    b[0] <- 9;
    give a[0] + b[0];
}
task copy(dst: mut []i64, src: []i64) -> i64 {
    dst[0] <- src[0];
    give dst[0];
}
task read_first(src: []i64, dst: mut []i64) -> i64 {
    give copy(dst, src);
}
task split(data: mut []i64) -> i64 {
    bind left = edit(data[:2]);
    bind right = edit(data[2:]);
    give pair(left, right);
}
task main() -> i64 {
    const Mid = 1 + 1;
    vary data = [1, 2, 3, 4];
    show pair(edit(data[:Mid]), edit(data[Mid:]));
    show copy(edit(data[:Mid]), data[Mid:]);
    show read_first(data[1:Mid], edit(data[Mid:]));
    show split(edit(data));
    vary buf = heap[i64](5, 1);
    bind prefix = buf[:Mid];
    bind middle = edit(buf[Mid:4]);
    bind empty = edit(buf[3:3]);
    buf[4] <- 11;
    middle[0] <- prefix[0] + buf[4];
    show middle[0];
    show len(empty);
    give 0;
}
"""
        tmp.write_text(ranges)
        assert run("run", tmp, "-O2").stdout == "16\n9\n2\n16\n12\n0\n"
        for args in ("pair(edit(a[:3]), edit(a[2:]))",
                     "copy(edit(a[2:]), a[1:3])",
                     "read_first(a[1:3], edit(a[2:]))",
                     "pair(edit(a[:read()]), edit(a[2:]))",
                     "copy(edit(a[:2]), a[2:a[0]])"):
            tmp.write_text(ranges.split("task main")[0] +
                           "task main() -> i64 { vary a = [1,2,3,4]; give " + args + "; }")
            assert "E419" in run("check", tmp, status=1).stderr
        for code, body in [
            ("E420", "vary a = [1,2,3]; bind m = edit(a[:2]); bind r = a[1:];"),
            ("E420", "vary a = [1,2,3]; bind m = edit(a[1:]); show a[1];"),
            ("E420", "vary a = [1,2,3]; bind m = edit(a[1:]); a[read()] <- 0;"),
            ("E407", "vary a = [1,2,3]; bind r = a[1:]; a[1] <- 0;"),
            ("E407", "vary a = [1,2,3]; bind r = a[1:]; bind m = edit(a[:2]);"),
            ("E407", "vary a = [1,2,3]; bind r = a[1:][:1]; bind m = edit(a[1:]);"),
            ("E420", "vary a = heap(3); bind m = edit(a[1:1]); bind b = move(a);"),
            ("E407", "vary a = heap(3); bind r = a[1:2]; free(a);"),
            ("E420", "vary a = heap(2); bind m = edit(a); free(a);"),
            ("E407", "vary a = heap(2); bind r = borrow(a); bind m = edit(a);"),
            ("E403", "bind a = [1]; bind m = edit(a);"),
            ("E411", "bind a = heap(2); when read() > 0 { bind b = move(a); } free(a);"),
            ("E413", "bind a = heap(2); when read() > 0 { free(a); } else { bind b = move(a); } show a[0];"),
            ("E413", "bind b = heap(2); bind c = move(b); show b[0];"),
            ("E407", "bind b = heap(2); bind c = borrow(b); free(b);"),
            ("E407", "bind a = arena(3); bind b = alloc(a, 2); free(a);"),
            ("E407", "bind a = arena[bool](2); bind b = alloc(a, 1); bind c = move(a);"),
            ("E410", "bind a = arena[bool](1); bind b = alloc(a, 1); free(b);"),
            ("E349", "bind a = arena[[text;2]](1); bind b = alloc(a, 1);"),
            ("E301", "bind a = arena[bool](2); bind b = alloc(a, 2, 1);"),
            ("E348", "bind a = arena[bool,i64](2);"),
            ("E405", "bind a = arena[[]i64](2);"),
            ("E334", "bind a = heap[bool](2); bind b = alloc(a, 1);"),
            ("E416", "vary b = heap(2); b <- b;")]:
            tmp.write_text("task main() -> i64 {" + body + "give 0; }")
            assert code in run("check", tmp, status=1).stderr
        tmp.write_text("task main() -> i64 { bind a = arena(2); bind b = alloc(a, 3); give 0; }")
        assert "exhausted" in run("run", tmp, status=2).stderr
        tmp.write_text("task bad(m: []i64, n: i64) -> i64 { give 0; } task main() -> i64 { bind p = allocator(4,bad); bind a = alloc(p,2); bind b = alloc(p,2); give 0; }")
        assert "overlap" in run("run", tmp, status=2).stderr
        place = "task place(m: []i64, n: i64) -> i64 { give 0; } "
        pool = "bind p = allocator[text](2, place); "
        for code, body in [
            ("E349", "bind b = alloc(p, 1);"),
            ("E417", 'bind b = alloc(p, 1, "x"); bind c = move(b); free(p);'),
            ("E413", 'bind b = alloc(p, 1, "x"); free(b); show b[0];')]:
            tmp.write_text(place + "task main() -> i64 {" + pool + body + "give 0; }")
            assert code in run("check", tmp, status=1).stderr
        tmp.write_text(place + 'task seed() -> text { show 9; give "L" + input(); } '
                       'task main() -> i64 {' + pool +
                       'bind q = move(p); bind b = alloc(q, 2, seed()); '
                       'show b[1]; free(b); free(q); give 0; }')
        assert run("run", tmp, "-O2", stdin="P\n").stdout == "9\nLP\n"
        for expr in ("arena[[i64;2]](1152921504606846976)",
                     "allocator[[i64;2]](1152921504606846976, place)"):
            tmp.write_text(place + "task main() -> i64 { bind a = " + expr + "; give 0; }")
            assert "exhausted" in run("run", tmp, status=2).stderr
        tmp.write_text("task main() -> i64 { vary a = heap[[i64;2]](3); a[2][1] <- 5; show a[2][1]; give 0; }")
        assert run("run", tmp).stdout == "5\n"
        tmp.write_text("task main() -> i64 { show repeat[text](3, \"LP\"); give 0; } task repeat[T](n:i64, x:T) -> T { when n == 0 { give x; } give repeat[T](n-1,x); }")
        assert run("run", tmp, "-O2").stdout == "LP\n"
        tmp.write_text("task main() -> i64 { bind b = heap(2); cycle read() > 0 { free(b); give 0; } free(b); give 0; }")
        run("run", tmp, stdin="1\n")
        run("run", tmp, stdin="0\n")
        tmp.write_text("choice C { A; B; } task main() -> i64 { bind b = heap(1); match C.A { A { free(b); } B {} } give b[0]; }")
        assert "E411" in run("check", tmp, status=1).stderr
        lib = Path("numbers.larp")
        lib.write_text("task secret() -> i64 { give 5; }")
        tmp.write_text("use numbers; task main() -> i64 { give numbers::secret(); }")
        assert "E509" in run("check", tmp, status=1).stderr
        lib.write_text("use other; pub task secret() -> i64 { give 5; }")
        Path("other.larp").write_text("use numbers;")
        assert "E501" in run("check", tmp, status=1).stderr
        lib.write_text("pub task secret() -> i64 {\n    give true;\n}")
        err = run("check", tmp, status=1).stderr
        assert "numbers.larp:2:10: E301" in err, err
        tmp.write_text("use missing; task main() -> i64 { give 0; }")
        assert "E503" in run("check", tmp, status=1).stderr
        tmp.write_text("task main() -> i64 { bind a: Result[text, i64] = Err(17); match a { Ok(_) {give 1;} Err(e) {show e;give 0;} } }")
        assert run("run", tmp).stdout == "17\n"
        tmp.write_text("use numbers; use numbers; task main() -> i64 { give 0; }")
        assert "E507" in run("check", tmp, status=1).stderr
        tmp.write_text("task main() -> i64 { give unknown::call(); }")
        assert "E511" in run("check", tmp, status=1).stderr
        lib.write_text("pub const Size = 2 + 1;")
        tmp.write_text("use numbers; task main() -> i64 { bind a: [i64; numbers::Size] = [1,2,3]; show numbers::Size; give 0; }")
        assert run("run", tmp).stdout == "3\n"
        Path("library.larp").write_text("export task plus(n: i64) -> i64 { give n + 1; }")
        run("build", "library.larp", "--emit-obj", "--emit-ir", "-O3")
        assert "call ptr @lp_mark" not in Path("library.ll").read_text()
        assert "E386" in run("build", f, "--emit-obj", status=1).stderr
        Path("caller.c").write_text("#include <stdint.h>\nextern int64_t plus(int64_t);\nint64_t roundtrip(int64_t n){return plus(n);}\n")
        tmp.write_text("extern task roundtrip(n: i64) -> i64; task main() -> i64 { unsafe { show roundtrip(41); } give 0; }")
        obj = "library.obj" if os.name == "nt" else "library.o"
        assert run("run", tmp, "--link", obj, "--link", "caller.c").stdout == "42\n"
        leftovers = list(Path(".").glob(".larc-*"))
        assert not leftovers, [(p, list(p.iterdir()) if p.is_dir() else None) for p in leftovers]
    finally:
        os.chdir("..")
