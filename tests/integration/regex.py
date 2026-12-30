"""Compare supported regular expressions against Python's scalar matcher."""
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
program = """
use std.regex;
task check(pattern: text, s: text) -> Result[i64, text] {
    bind pos = regex::find(pattern, s)?;
    bind partial = regex::search(pattern, s)?;
    bind whole = regex::full_match(pattern, s)?;
    show pos;
    when partial { show 1; } else { show 0; }
    when whole { show 1; } else { show 0; }
    give Ok(0);
}
task main() -> i64 {
    vary n = read();
    cycle n > 0 {
        bind pattern = input();
        bind s = input();
        match check(pattern, s) {
            Ok(code) {}
            Err(msg) { show -2; }
        }
        n <- n - 1;
    }
    give 0;
}
"""
patterns = ["", "a", "^$", "$", "^a+", "a?a", "a*b*", "ab?c", "a+a*b", "[^b]*b$",
            "[a-cA-Z_]+", "[^-]+", r"\w+\s*\d+", r"[\dA-F]+", r"\.\+\*\?",
            r"\^\$", ".*a?b", ".*z", "中.🙂", "[α-ω]+", "a*b+c?d*$", r"\\", r"\]"]
texts = ["", "a", "aab", "abc", "aaabcddd", "abb", "Xz", "z 25", "a_f9",
         "a\t5", "中🌍🙂", "αβγ🌍a", "x-.+*?", "^$", "\\", "]", "xaabac"]
invalid = ["?", "+", "**", "a++", "a$z", "a^b", "[]", "[", "[^]", "[\\", "[z-a]",
           r"[\d-z]", r"\q", "\\", "[a", "a|b", "a{2}", "(x)", r"\1"]
lines, expected = [], []
for p in patterns:
    compiled = re.compile(p, re.ASCII)
    for s in texts:
        lines.extend([p, s])
        m = compiled.search(s)
        expected.extend([m.start() if m else -1, int(bool(m)), int(bool(compiled.fullmatch(s)))])
for p in invalid:
    lines.extend([p, "a"])
    expected.append(-2)
# This family explodes under recursive backtracking.
lines.extend(["a*" * 48 + "b", "a" * 2500])
expected.extend([-1, 0, 0])
payload = (str(len(lines) // 2) + "\n" + "\n".join(lines) + "\n").encode()
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    (work / "matcher.larp").write_text(program, encoding="utf8")
    for compiler in ("larprog", "c"):
        sp.run([larc, "build", "matcher.larp", "--compiler=" + compiler, "-O2"],
               cwd=work, timeout=120, check=True)
        binary = work / ("matcher" + larc.suffix)
        out = sp.check_output([binary], input=payload, cwd=work, timeout=30)
        values = list(map(int, out.split()))
        assert len(values) == len(expected), (compiler, values[-20:])
        for i, (actual, wanted) in enumerate(zip(values, expected)):
            assert actual == wanted, (compiler, i, actual, wanted, lines[i // 3 * 2:i // 3 * 2 + 2])
