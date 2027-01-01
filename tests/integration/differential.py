"""Exercise both compiler implementations through the public driver."""
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()
diagnostic = re.compile(rb"^(.+):(\d+):(\d+): E(\d{3}) (.+)$")


def invoke(mode, command, path, *flags, stdin=b""):
    result = sp.run([larc, command, path, "--compiler=" + mode, *flags],
                    input=stdin, cwd=work, capture_output=True, timeout=120)
    assert b"Sanitizer" not in result.stderr and b"runtime error:" not in result.stderr, result
    return result


def compare(path, *flags, error=None, location=True):
    results = []
    for mode in ("c", "larprog"):
        p = invoke(mode, "check", path, *flags)
        assert not p.stdout, p
        if error is None:
            assert p.returncode == 0 and not p.stderr, p
            continue
        assert p.returncode == 1, p
        lines = p.stderr.splitlines()
        match = diagnostic.fullmatch(lines[0])
        assert match and int(match[4]) == error, p
        assert b"^" in lines[2] and lines[3].startswith(b"hint: "), p
        results.append((Path(match[1].decode()), int(match[2]), int(match[3]), lines[1]))
    if error is not None and location:
        assert results[0] == results[1], (path, results)
    return results


def execute(path, stdin=b"", flags=(), expected_status=0):
    results = []
    for mode in ("c", "larprog"):
        p = invoke(mode, "run", path, *flags, stdin=stdin)
        assert p.returncode == expected_status, p
        results.append((p.stdout, p.stderr))
    assert results[0] == results[1], (path, results)
    return results[0]


with tempfile.TemporaryDirectory(dir=".") as d:
    work = Path(d).resolve()
    for folder in ("negative", "memory"):
        for path in sorted((root/"tests"/folder).glob("E*.larp")):
            compare(path, error=int(path.stem[1:]))
    for folder in ("examples", "std", "bootstrap"):
        for path in sorted((root/folder).rglob("*.lar*")):
            if path.suffix in (".lar", ".larp"):
                if path in (root/"std/dynamic.larp", root/"std/keyed.larp", root/"std/scoped.larp"):
                    # The seed predates Grow and Closure. Pin the precise boundary
                    # and check a native round trip for this new module.
                    seed = invoke("c", "check", path, "--lib")
                    assert seed.returncode == 1 and b"E341" in seed.stderr, seed
                    native = invoke("larprog", "fmt", path)
                    assert native.returncode == 0 and not native.stderr, native
                    formatted = work/path.name
                    formatted.write_bytes(native.stdout)
                    checked = invoke("larprog", "check", formatted, "--lib")
                    assert checked.returncode == 0 and not checked.stderr, checked
                    assert invoke("larprog", "fmt", formatted).stdout == native.stdout
                    continue
                compare(path, "--lib")
                seed = invoke("c", "fmt", path)
                native = invoke("larprog", "fmt", path)
                assert seed.returncode == native.returncode == 0, (seed, native)
                assert seed.stdout == native.stdout and not native.stderr, path
    compare(root/"bootstrap/check.larp")

    main = work/"main file.larp"
    dep = work/"dep.larp"
    dep.write_bytes(b"pub task f() -> i64 {\n give 2;\n}")
    for source in ["", " \t\r\n", 'use dep;\r\ntask f() -> bool {\r\n\t// } π🌍  \r\n\nshow "{";\n give 1;\n }']:
        main.write_bytes(source.encode())
        seed = invoke("c", "fmt", main)
        native = sp.run([larc, "fmt", main], capture_output=True, timeout=30)
        assert seed.returncode == native.returncode == 0 and not native.stderr, native
        assert main.read_bytes() == source.encode() and native.stdout == seed.stdout
        main.write_bytes(native.stdout)
        assert invoke("larprog", "fmt", main).stdout == native.stdout
    dep.write_bytes(b"pub task f( {")
    invalid = invoke("larprog", "fmt", main)
    assert invalid.returncode == 1 and not invalid.stdout and b"dep.larp:" in invalid.stderr, invalid
    main.write_text("""record Box[T] { value: T; }
task extract[T](x: T) -> i64 { give x.value + 1; }
task inc[T](x: T) -> T { give x + 1; }
task number(x: i64) -> i64 { give x; }
task convert[T](x: T) -> i64 { give number(x); }
task flip[A,B](a: A, b: B, n: i64) -> A {
    when n == 0 { give a; }
    bind other = flip[B,A](b, a, n - 1);
    give a;
}
task main() -> i64 {
    show extract[Box[i64]](Box[i64](41));
    show inc[i64](40);
    show convert[i64](40);
    show flip[text,i64]("ok", 1, 2);
    give 0;
}""")
    compare(main)
    assert execute(main)[0].splitlines() == [b"42", b"41", b"40", b"ok"]
    for declarations, calls in [
        ("task one[T]() -> T { give 1; }", "show one[i64](); show one[bool]();"),
        ("task set[T](x:T) -> i64 { vary y = 0; y <- x; give y; }", "show set[bool](true);"),
        ("task f(x:i64) -> i64 { give x; } task pass[T](v:T) -> i64 { give f(v); }",
         'show pass[i64](1); show pass[text]("a");'),
        ("record Box[T] { value:T; } task get[T](x:T) -> i64 { give x.value; }",
         "show get[Box[i64]](Box[i64](1)); show get[Box[bool]](Box[bool](true));"),
    ]:
        main.write_text(declarations + " task main() -> i64 { " + calls + " give 0; }")
        compare(main, error=301, location=False)
        failure = invoke("larprog", "check", main)
        assert b"expected " in failure.stderr and b", found " in failure.stderr, failure

    for source, detail in [
        ("record Box[T] { v:T; } task main() -> i64 { "
         "bind b:Box[[i64; 2]] = Box[[bool; 2]]([true, false]); give 0; }",
         b"expected Box[[i64; 2]], found Box[[bool; 2]]"),
        ("task f() -> Result[i64, text] { give Ok(1); } "
         "task main() -> i64 { give f(); }", b"expected i64, found Result[i64, text]"),
        ("task main() -> i64 { when 42 { give 0; } give 1; }", b"expected bool, found i64"),
        ('const X = 1 + "a"; task main() -> i64 { give X; }', b"expected i64, found text"),
        ("task main() -> i64 { bind a = [1, 2]; give a[:]; }", b"expected i64, found []i64"),
    ]:
        main.write_text(source)
        failure = invoke("larprog", "check", main)
        assert failure.returncode == 1 and not failure.stdout, failure
        assert b"E301 type mismatch (" + detail + b")" in failure.stderr, failure
    main.write_text("use dep; task main() -> i64 { give dep::f(); }")
    for ending in ("\n", "\r\n"):
        dep.write_bytes(ending.join(["// π", "pub task f() -> i64 {",
                                     "\tgive true;", "}"]).encode())
        failures = compare(main, error=301)
        assert failures[0][:3] == (dep, 3, 7), failures
    for code, src in [
        (104, "task main() -> i64 { show \"🌍\"; give @; }"),
        (305, "task main() -> i64 { give 9223372036854775808; }"),
        (382, "extern task lp_arg(i: c_int, status: *i64) -> text;"),
        (383, "extern task arbitrary() -> text;"),
        (384, "extern task invalid(value: bool) -> i64;"),
    ]:
        main.write_bytes(src.encode())
        compare(main, "--lib", error=code)
    # The C scanner anchors malformed strings at the opening quote. The
    # LarProg diagnostic identifies the exact bad byte after the valid prefix.
    for bad, code in [(b"\x00", 102), (b"\xff", 107), (b"\xed\xa0\x80", 107)]:
        prefix = 'task main() -> i64 {\n    show "π'.encode()
        main.write_bytes(prefix + bad + b'"; give 0; }')
        for mode in ("c", "larprog"):
            p = invoke(mode, "check", main)
            assert p.returncode == 1 and f"E{code}".encode() in p.stderr, p
            if mode == "larprog":
                assert b":2:13:" in p.stderr and b"hint:" in p.stderr, p
                p.stderr.decode("utf8")
    dep.write_text("extern task duplicate() -> i64;")
    main.write_text("use dep; extern task duplicate() -> i64;")
    compare(main, "--lib", error=385, location=False)

    # Stage 0 reports the enclosing task for restricted operations.
    # Stage 2 can point at the offending instruction.
    for code, statement in [(388, "bind a = heap(2);"), (389, "show read();"),
                            (390, 'show "a" + "b";')]:
        main.write_text("task main() -> i64 { " + statement + " give 0; }")
        compare(main, "--freestanding", error=code, location=False)

    examples = root/"examples"
    for name, stdin in [("modules/main", b"2\n"), ("modules/main", b"0\n"),
                        ("generics", b""), ("branches", b""), ("typed_memory", b""),
                        ("text", "π\n".encode())]:
        execute(examples/(name + ".larp"), stdin, ("-O2",))
    execute(examples/"freestanding.larp", flags=("--freestanding",))
    main.write_text("task main() -> i64 { give 23; }")
    execute(main, expected_status=23)
    main.write_text("task main() -> i64 { give 42 / read(); }")
    _, err = execute(main, b"0\n", expected_status=2)
    assert b"division" in err
    assert not list(work.glob(".larc-*"))
