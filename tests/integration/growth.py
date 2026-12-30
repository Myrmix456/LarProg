"""Grow, rehash and swap buffers without invalidating outstanding loans."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()

source = r'''
use std.dynamic;
use std.vec;
use std.maps;
use std.strings;

task verify() -> Result[i64, text] {
    vary xs = heap[vec::Vec[f64]](0);
    vary map = heap[maps::HashMap[text]](1, maps::empty[text](""));
    vary set = heap[maps::HashSet](0, maps::empty_set());
    vary i = 0;
    cycle i < 2048 {
        bind key = strings::integer(i);
        bind a = dynamic::push[f64](grow(xs), f64(i) + 0.5)?;
        bind b = dynamic::put[text](grow(map), key, "v" + key)?;
        bind c = dynamic::add(grow(set), key)?;
        when a != i + 1 { give Err("bad length"); }
        when b != a { give Err("lost map entry"); }
        when c != b { give Err("lost set entry"); }
        i <- i + 1;
    }
    show vec::capacity[f64](xs[:]);
    show len(map);
    show len(set);
    vary moved = move(xs);
    bind changed = dynamic::push[f64](grow(moved), 1.5)?;
    show vec::capacity[f64](moved[:]);
    i <- 0;
    cycle i < 2048 {
        bind key = strings::integer(i);
        when vec::get[f64](moved[:], i)? != f64(i) + 0.5 { give Err("bad vector"); }
        when maps::get[text](map[:], key)? != "v" + key { give Err("bad entry"); }
        when !maps::contains(set[:], key) { give Err("missing key"); }
        when i % 2 == 0 {
            when !maps::discard(edit(set), key) { give Err("bad discard"); }
            when !maps::remove[text](edit(map), key) { give Err("bad removal"); }
        }
        i <- i + 1;
    }
    show maps::count[text](map[:]);
    show maps::set_count(set[:]);
    free(moved);
    vary table = heap[maps::HashMap[i64]](5, maps::empty[i64](0));
    bind keys = ["c", "g", "k", "o"];
    i <- 0;
    cycle i < 4 {
        bind index = maps::put[i64](edit(table), keys[i], i)?;
        i <- i + 1;
    }
    bind replaced = dynamic::put[i64](grow(table), "g", 42)?;
    show len(table);
    bind inserted = dynamic::put[i64](grow(table), "", 3)?;
    show len(table);
    show maps::get[i64](table[:], "g")?;
    show maps::get[i64](table[:], "")?;
    i <- 0;
    cycle i < 128 {
        vary tmp = heap[vec::Vec[i64]](1);
        bind pushed = dynamic::push[i64](grow(tmp), i)?;
        when vec::get[i64](tmp[:], 0)? != i { give Err("cache ownership"); }
        i <- i + 1;
    }
    give Ok(0);
}
task main() -> i64 {
    match verify() {
        Ok(status) { give status; }
        Err(msg) { show msg; give 1; }
    }
}
'''
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "grow_buffer.larp"
    src.write_text(source, encoding="utf8")
    for opt in ("-O0", "-O3"):
        p = sp.run([larc, "run", src, opt], cwd=work, text=True, capture_output=True, timeout=100)
        assert not p.returncode and p.stdout.splitlines() == [
            "2048", "4097", "4097", "4096", "1024", "1024", "5", "9", "42", "3"], p

    header = """
task swap(a: Grow[i64], b: Grow[i64]) -> i64 { give swap_storage(a, b); }
task tick(a: Grow[i64]) -> i64 { give len(a); }
task bad(a: Grow[i64]) -> i64 { BODY }
task main() -> i64 { vary xs = heap(2); CODE give 0; }
"""
    for code, error in [
        ("guard = xs[:]; show tick(grow(xs));", 407),
        ("guard = edit(xs); show tick(grow(xs));", 420),
        ("guard = move(xs); show tick(grow(xs));", 413),
        ("guard = grow(xs);", 429),
        ("guard = [1,2]; show tick(grow(guard));", 429),
        ("guard = heap(2); show tick(grow(guard));", 403),
        ("guard = swap(grow(xs), grow(xs));", 419),
        ("guard = xs[0] + tick(grow(xs));", 419),
    ]:
        src.write_text(header.replace("BODY", "give 0;").replace("CODE", "bind " + code))
        p = sp.run([larc, "check", src], cwd=work, capture_output=True, text=True, timeout=30)
        assert p.returncode == 1 and f"E{error}" in p.stderr, (code, p)
    src.write_text(header.replace("BODY", "bind guard = a[:]; give tick(a);").replace("CODE", ""))
    p = sp.run([larc, "check", src], cwd=work, capture_output=True, text=True, timeout=30)
    assert p.returncode == 1 and "E407" in p.stderr, p
