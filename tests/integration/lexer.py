"""Compare the native LarProg lexer with scan() on identical file bytes."""
from pathlib import Path
import re
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc, reference = (Path(p).resolve() for p in sys.argv[1:])


def run(*args):
    return subprocess.run(args, capture_output=True, timeout=30)


def compare(program, path):
    expected = run(reference, path)
    actual = run(program, path, "--dump")
    assert expected.returncode in (0, 1), (path, expected.stderr[:200])
    assert actual.returncode == expected.returncode, (
        path, actual.returncode, actual.stderr[:200], actual.stdout[:100])
    if expected.returncode:
        match = re.search(rb":(\d+):(\d+): E(\d+) ", expected.stderr)
        assert match, (path, expected.stderr[:200])
        line, col, code = map(int, match.groups())
        lines = path.read_bytes().split(b"\n")
        offset = sum(len(s) + 1 for s in lines[:line-1]) + col - 1
        assert actual.stdout.splitlines() == [str(code).encode(), str(offset).encode()], (
            path, code, offset, actual.stdout[:100])
    else:
        a = actual.stdout.splitlines()
        b = expected.stdout.splitlines()
        if a != b:
            i = next((i for i, pair in enumerate(zip(a, b)) if pair[0] != pair[1]),
                     min(len(a), len(b)))
            raise AssertionError((path, i, a[i:i+6], b[i:i+6]))


with tempfile.TemporaryDirectory(dir=".") as temp:
    work = Path(temp).resolve()
    program = work / ("lex.exe" if sys.platform == "win32" else "lex")
    src = root / "bootstrap/lex.larp"
    subprocess.run([larc, "build", src, "-O2"], cwd=work, check=True, timeout=300)
    corpus = sorted(path for folder in ("examples", "std", "bootstrap", "tests")
                    for path in (root / folder).rglob("*") if path.suffix in (".lar", ".larp"))
    for path in corpus:
        compare(program, path)
    sample = work / "test input.larp"
    cases = [
        b"", b" \r\n\t\v\f", b"/", b"// eof", b"// first\r\n// next\nfoo_23",
        b"task bind vary give when else cycle unsafe show true false i64 bool record "
        b"text free mut choice match use pub const extern export void c_int",
        b"-> <- == != <= >= ?.[](){}:;,=+-*/%&!<> 123x task2 _",
        b"1<<2>>3 & ~4 ^ 5 | 6 <<-1 >= << >> <= <- &a",
        b"aa axx b00l C_int c_Int choiCe test txxt whit exampl enum wxyz xyz",
        ("//" + "Ж🙂a" * 8192 + "\nshow \"α中💡\";").encode(),
        b'"" "a\\n\\r\\t\\"\\\\"', '"Ім’я 🌍 世界"// ї\nx'.encode(),
        b'"unterminated', b'"line\r"', b'"line\n"', b'"bad\\q"', b'"trailing\\',
        '  "ї" @'.encode(), b"ok\n  $", b";" * 65536, b";" * 65537,
        b"//" + b"x" * (1048576 - 2), b" " * 1048577,
    ]
    for symbol in b"#$'@\\^`|~":
        cases.append(bytes([symbol]))
    for data in cases:
        sample.write_bytes(data)
        compare(program, sample)
    for data in (b"x\0y", b'"\xff"'):
        sample.write_bytes(data)
        result = run(program, sample)
        assert result.returncode == 2 and result.stdout.strip() == b"invalid UTF-8 text"
    sample.write_bytes(b"task main() -> i64 { give 0; }")
    assert run(program, sample).stdout.strip() == b"11"
    assert run(program).returncode == 2
    assert run(program, sample, "--invalid").returncode == 2
    assert run(program, work / "missing.larp").returncode == 2
    assert run(program, src).returncode == 0
    print(f"Matched Stage 0 on {len(corpus)} source files and {len(cases)} boundary cases")
