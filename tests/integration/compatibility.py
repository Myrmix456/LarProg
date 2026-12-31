"""Keep previously published source declarations and compile a legacy client."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "scripts"))
import api_compat as api

driver = Path(sys.argv[1]).resolve()
sp.run([sys.executable, root / "scripts/api_compat.py"], check=True, timeout=30)
sp.run([sys.executable, root / "scripts/api_compat.py", "--boundaries"], check=True, timeout=30)
ffi = 'use std.thread as th; extern "C" task schedule(n: i64) -> i64;'
for altered in [ffi.replace("thread", "other"), ffi.replace("n: i64", "n: *i64")]:
    assert len(list(api.differences(api.boundaries(ffi), api.boundaries(altered)))) == 1
sample = '''
// pub task fake()
pub task size(a: [i64; 2]) -> i64 { show "pub record Phantom {}"; give len(a); }
pub record Pair[T] { first: T; second: T; }
pub const Marker = "//";
pub choice State { Idle; Ready(i64); }
'''
original = api.declarations(sample)
assert sorted(original) == ["Marker", "Pair", "State", "size"]
compatible = sample.replace("give len(a);", "give 2;").replace("first:", "first // comment\n:")
assert not list(api.differences(original, api.declarations(compatible + "pub const More = 1;")))
for old, new in (("i64; 2", "i64; 3"), ("pub task", "task"), ("Ready(i64)", "Ready(text)"),
                 ("first: T; second: T;", "second: T; first: T;"), ('"//"', '"x"')):
    assert len(list(api.differences(original, api.declarations(sample.replace(old, new))))) == 1

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    # This file uses the explicit associated types and ungrouped future API.
    client = work / "client.larp"
    client.write_text("""
use std.async;
trait HasValue { type Item; value: Item; }
record Number { value: i64; }
task get[T: HasValue[i64]](x: T) -> i64 { give x.value; }
task worker(n: i64) -> i64 { give get[Number](Number(n + 1)); }
task run() -> Result[i64, text] {
    bind job = async::spawn(worker, 41)?;
    give async::await(job);
}
task main() -> i64 {
    match run() { Ok(n) { show n; give 0; } Err(msg) { show msg; give 1; } }
}
""")
    result = sp.run([driver, "run", client], cwd=work, text=True, capture_output=True, timeout=90)
    assert (result.returncode, result.stdout, result.stderr) == (0, "42\n", ""), result
