import random, subprocess, sys, tempfile
from pathlib import Path
rng = random.Random(2026)
with tempfile.TemporaryDirectory() as d:
    file = Path(d)/"f.larp"
    seeds = [b"", b"\x00", b"("*500, b"1+"*10000+b"1", b"!"*500+b"true", b"9"*1000]
    seeds += [b'"\xff"', b'"\xc0\x80"', b'"\xed\xa0\x80"', b'"\xf4\x90\x80\x80"',
              b'"\\', b'['*200+b'1'+b']'*200, b'a[0]'*300, b'a'+b'.x'*500,
              b'borrow('*200+b'x'+b')'*200, b'heap(0)[-1]', b'[1][::]']
    seeds += [b'edit(', b'edit(edit(x))', b'heap[text](2)', b'a['*256+b'i64'+b']'*256+b'(0)',
              b'id['+b'['*200+b'i64'+b';1]'*200+b'](1)', b'alloc(pool,)', b'edit(a[:])[0]']
    seeds += [b"Result[i64, text].Ok(1)" + b"?"*500, b"Ok(?)", b"match", b"Result[Result[i64,bool],text].Err()",
              b"bad::name(1)", b"bad::", b"Result[i64,i64].", b"Result[i64,bool].Err(false)?"]
    seeds += [b"~"*500+b"1", b"1<<"*512+b"1", b"1 >> -1", b"1 <<-",
              b"1 | ^ 2", b"true & true", b"1&&x", b"(1<<63) >> 64"]
    for i in range(100):
        seeds.append(rng.randbytes(rng.randrange(200)))
    for data in seeds:
        file.write_bytes(b"task main() -> i64 { give "+data+b"; }")
        for mode in ("c", "larprog"):
            p = subprocess.run([sys.argv[1], "check", file, "--compiler=" + mode],
                               capture_output=True, timeout=10)
            if (p.returncode not in (0, 1) or p.stdout or
                    (p.returncode and b"hint:" not in p.stderr) or
                    b"Sanitizer" in p.stderr or b"runtime error:" in p.stderr):
                raise RuntimeError((mode, data, p.stderr))
