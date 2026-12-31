"""Exercise binary UTF-8 against Python and round-trip every Unicode scalar."""
from pathlib import Path
import codecs
import random
import subprocess as sp
import sys
import tempfile

driver = Path(sys.argv[1]).resolve()
program = """
use std.utf8 as codec;
task all_scalars() -> i64 {
    vary code = 0;
    vary total = 0;
    vary source = heap(1024);
    vary dest = heap(4096);
    vary back = heap(1024);
    cycle code < 1114112 {
        when code == 55296 { code <- 57344; }
        vary i = 0;
        cycle i < 1024 { source[i] <- code + i; i <- i + 1; }
        match codec::encode(edit(dest), source[:]) {
            Ok(n) {
                total <- total + n;
                match codec::decode(edit(back), dest[:n]) {
                    Ok(m) { when m != 1024 { give -1; } }
                    Err(e) { give -2; }
                }
            }
            Err(e) { give -3; }
        }
        i <- 0;
        cycle i < 1024 { when source[i] != back[i] { give -4; } i <- i + 1; }
        code <- code + 1024;
    }
    give total;
}
task main() -> i64 {
    show all_scalars();
    vary cases = read();
    vary src = heap(64);
    vary dst = heap(256);
    cycle cases > 0 {
        bind kind = read();
        bind n = read();
        bind capacity = read();
        vary i = 0;
        cycle i < n { src[i] <- read(); i <- i + 1; }
        i <- 0;
        cycle i < len(dst) { dst[i] <- -77; i <- i + 1; }
        vary written = 0;
        when kind == 0 {
            match codec::decode(edit(dst[:capacity]), src[:n]) {
                Ok(m) { written <- m; show m; }
                Err(e) { show -1 - e.offset; }
            }
        } else {
            match codec::encode(edit(dst[:capacity]), src[:n]) {
                Ok(m) { written <- m; show m; }
                Err(e) { show -1 - e.offset; }
            }
        }
        i <- 0;
        cycle i < written { show dst[i]; i <- i + 1; }
        cycle i < len(dst) { when dst[i] != -77 { give 4; } i <- i + 1; }
        cases <- cases - 1;
    }
    give 0;
}
"""
cases = []
expected = [sum(len(chr(c).encode()) for c in range(0x110000) if not 0xd800 <= c <= 0xdfff)]


def add(kind, values, capacity=256, error=None):
    cases.extend([kind, len(values), capacity, *values])
    if error is not None:
        expected.append(-1 - error)
        return
    try:
        output = list("".join(map(chr, values)).encode()) if kind else list(map(ord, bytes(values).decode()))
    except UnicodeError as exc:
        expected.append(-1 - exc.start)
        return
    if len(output) > capacity:
        expected.append(-1 - capacity)
    else:
        expected.extend([len(output), *output])


rng = random.Random(0x8F)
for values in ([], [0, 1, 127, 128, 2047, 2048, 55295, 57344, 65535, 65536, 1114111],
               list(map(ord, "Лар🌍á")), *[[rng.randrange(0x110000) for _ in range(15)] for _ in range(64)]):
    add(1, values)
    if any(0xd800 <= c <= 0xdfff for c in values):
        continue
    data = list("".join(map(chr, values)).encode())
    add(0, data, len(values))
    if data:
        add(1, values, len(data) - 1)
        add(0, data, len(values) - 1)
for lead in range(256):
    for suffix in ([], [0x80], [0x80, 0x80], [0xbf, 0xbf, 0xbf], [0x41, 0xff]):
        add(0, [0, 65, lead, *suffix])
for illegal in (-1, 256, 2**63 - 1):
    add(0, [65, illegal], error=1)
    add(0, [65, 224, illegal, 128], error=1)
for illegal in (-1, 0xd800, 0xdfff, 0x110000, 2**63 - 1):
    add(1, [65, illegal], error=1)

cursor = count = 0
while cursor < len(cases):
    cursor += 3 + cases[cursor + 1]
    count += 1
payload = "\n".join(map(str, [count, *cases])) + "\n"


def verify(program, payload, expected):
    with tempfile.TemporaryDirectory(dir=".") as scratch:
        work = Path(scratch).resolve()
        src = work / "codec.larp"
        src.write_text(program)
        for mode in ("c", "larprog"):
            for opt in ("-O0", "-O3"):
                p = sp.run([driver, "run", src, "--compiler=" + mode, opt], input=payload,
                           text=True, cwd=work, capture_output=True, timeout=120)
                assert not p.returncode and not p.stderr, (mode, opt, p.returncode, p.stderr)
                actual = list(map(int, p.stdout.splitlines()))
                assert len(actual) == len(expected), (mode, opt, len(actual), len(expected))
                for i, (found, want) in enumerate(zip(actual, expected)):
                    assert found == want, (mode, opt, i, found, want)


verify(program, payload, expected)

# Compare each accepted chunk, including retries after failed writes.

program = """
use std.utf8 as codec;
task main() -> i64 {
    vary state = codec::decoder();
    vary src = heap(64);
    vary dst = heap(64);
    vary cases = read();
    cycle cases > 0 {
        bind n = read();
        when n == -1 {
            match codec::finish(state) {
                Ok(end) { show end; }
                Err(e) { show -1 - e.offset; }
            }
            state <- codec::decoder();
        } else {
            bind capacity = read();
            vary i = 0;
            cycle i < n { src[i] <- read(); i <- i + 1; }
            i <- 0;
            cycle i < len(dst) { dst[i] <- -77; i <- i + 1; }
            i <- 0;
            match codec::feed(state, edit(dst[:capacity]), src[:n]) {
                Err(e) { show -1 - e.offset; }
                Ok(chunk) {
                    state <- chunk.state;
                    show chunk.written;
                    cycle i < chunk.written { show dst[i]; i <- i + 1; }
                }
            }
            cycle i < len(dst) { when dst[i] != -77 { give 5; } i <- i + 1; }
        }
        cases <- cases - 1;
    }
    bind bad = codec::Decoder(1, 3, [0, 0, 0]);
    match codec::finish(bad) { Ok(k) { give 6; } Err(e) {} }
    bind overflow = codec::Decoder(9223372036854775807, 0, [0, 0, 0]);
    match codec::feed(overflow, edit(dst), src[:1]) { Ok(k) { give 7; } Err(e) {} }
    give 0;
}
"""
commands = []
expected = []


def stream(chunks):
    decoder = codecs.getincrementaldecoder("utf-8")()
    offset = 0
    for data, capacity in [*chunks, (None, 0)]:
        before = decoder.getstate()
        commands.append([-1] if data is None else [len(data), capacity, *data])
        try:
            values = list(map(ord, decoder.decode(data or b"", final=data is None)))
        except UnicodeDecodeError as exc:
            expected.append(-1 - (offset - len(before[0]) + exc.start))
            decoder.setstate(before)
            continue
        # Some Python versions buffer ED A0..BF until the third byte.
        # Strict single-shot decode already distinguishes this impossible
        # prefix from a truncated but completable scalar.
        suffix = decoder.getstate()[0]
        if suffix:
            try:
                suffix.decode("utf8")
            except UnicodeDecodeError as exc:
                if exc.reason != "unexpected end of data":
                    expected.append(-1 - (offset + len(data) - len(suffix)))
                    decoder.setstate(before)
                    continue
        if data is None:
            expected.append(offset)
        elif len(values) > capacity:
            expected.append(-1 - capacity)
            decoder.setstate(before)
        else:
            expected.extend([len(values), *values])
            offset += len(data)


sample = "a\0Л€🌍\U0010ffff".encode()
for i in range(len(sample) + 1):
    for j in range(i, len(sample) + 1):
        stream([(sample[:i], 64), (sample[i:j], 64), (sample[j:], 64)])
stream([(bytes([b]), 1) for b in sample])
stream([(b"ab\xf0", 2), (b"\x9f\x8c\x8dX", 1), (b"\x9f\x8c\x8dX", 2)])
for lead in range(256):
    for tail in (b"", b"\x80", b"\xbf", b"\x90\x80\x80", b"X"):
        stream([(b"abc", 3), (bytes([lead]), 1), (tail, 4)])
for _ in range(250):
    stream([(bytes(rng.randrange(256) for _ in range(rng.randrange(12))), 12) for _ in range(5)])
payload = str(len(commands)) + "\n" + "".join("\n".join(map(str, row)) + "\n" for row in commands)
verify(program, payload, expected)
