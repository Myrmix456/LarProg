"""Check bounded storage against a dictionary, including full probe chains."""
from pathlib import Path
import random
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()
program = """
use std.sparse;
task main() -> i64 {
    vary groups = read();
    cycle groups > 0 {
        bind capacity = read();
        bind length = read();
        vary cells = heap[sparse::Slot](capacity + 1);
        match sparse::init(edit(cells), length) {
            Ok(n) { show n; }
            Err(msg) { show -1; }
        }
        vary ops = read();
        cycle ops > 0 {
            bind write = read();
            bind index = read();
            bind value = read();
            when write == 1 {
                match sparse::set(edit(cells), index, value) {
                    Ok(old) { show old; }
                    Err(msg) { show msg; }
                }
            } else {
                match sparse::get(cells[:], index) {
                    Ok(found) { show found; }
                    Err(msg) { show msg; }
                }
            }
            show sparse::count(cells[:]);
            ops <- ops - 1;
        }
        groups <- groups - 1;
    }
    give 0;
}
"""

def bucket(index, capacity):
    def signed(x):
        return (x + 2**63) % 2**64 - 2**63
    product = signed(index * 7046029254386353131)
    high = (abs(product) // 65536) * (-1 if product < 0 else 1)
    return signed(index + high) % capacity


limit = 2**63 - 1
rng = random.Random(7731)
groups = [(0, 4), (3, -1), (2, 0), (1, limit), (3, limit), (8, limit), (17, limit)]
data, expected = [len(groups)], []
for cap, length in groups:
    ops = []
    table = {}
    expected.append(str(cap if cap and length >= 0 else -1))
    if cap and length >= 0:
        # All of these start at the last bucket, forcing wraparound.
        keys = [j for j in range(4096) if bucket(j, cap) == cap - 1][:cap + 1]
        assert len(keys) == cap + 1
        ops.extend((1, k, i + 1) for i, k in enumerate(keys))
        ops += [(1, keys[0], 0), (1, keys[-1], -2**63)]
        ops.extend((0, k, 0) for k in keys)
        keys += [-1, 0, 1, limit - 1, limit, *[j * 1024 for j in range(8)]]
        for _ in range(600):
            ops.append((rng.randrange(2), rng.choice(keys), rng.choice([0, 0, 17, -3, limit])))
    data.extend([cap, length, len(ops)])
    for write, key, value in ops:
        data.extend([write, key, value])
        if not 0 <= key < length:
            answer = "sparse: index out of bounds"
        elif write and value and key not in table and len(table) == cap:
            answer = "sparse: capacity exhausted"
        else:
            answer = str(table.get(key, 0))
            if write and value:
                table[key] = value
            elif write:
                table.pop(key, None)
        expected.extend([answer, str(len(table))])

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    payload = "".join(f"{n}\n" for n in data)
    for index, flags in enumerate((["--compiler=c", "-O3"], ["-O0"], ["-O3"])):
        src = work / f"case{index}.larp"
        src.write_text(program, encoding="utf8")
        out = sp.check_output([larc, "run", src, *flags], cwd=work, input=payload,
                              text=True, timeout=120)
        assert out.splitlines() == expected, flags
    if sys.platform == "linux":
        import resource

        def restrict_address_space():
            resource.setrlimit(resource.RLIMIT_AS, (64 << 20, 64 << 20))

        sp.run([larc, "build", root / "benchmarks/sparse.larp", "-O3"],
               cwd=work, check=True, timeout=120)
        for mode in (1, 2):
            out = sp.check_output([work / "sparse"], input=f"{mode}\n16777216\n1024\n", text=True,
                                  preexec_fn=restrict_address_space, timeout=30)
            assert int(out) == sum(range(1, 2**24, 1024))
