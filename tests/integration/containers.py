"""Collections, text, CSV and JSON on both compiler implementations."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile


root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()

source = r'''
use std.maps;
use std.vec;
use std.csv;
use std.json;
use std.random;
use std.strings;
use std.hash;

task containers() -> Result[i64, text] {
    vary v = heap[vec::Vec[i64]](3);
    bind a = vec::push[i64](edit(v), 10)?;
    bind b = vec::push[i64](edit(v), 20)?;
    match vec::push[i64](edit(v), 30) {
        Ok(n) { give Err("accepted excess item"); }
        Err(msg) {}
    }
    vary large = heap[vec::Vec[i64]](6);
    show vec::copy[i64](edit(large), v[:])?;
    show vec::capacity[i64](large[:]);
    show vec::push[i64](edit(large), 30)?;
    show vec::set[i64](edit(large), 1, 21)?;
    show vec::remove[i64](edit(large), 0)?;
    show vec::get[i64](large[:], 0)?;
    show vec::pop[i64](edit(large))?;
    show vec::clear[i64](edit(large));
    match vec::pop[i64](edit(large)) {
        Ok(n) { give Err("pop on empty"); }
        Err(msg) {}
    }

    // All four strings collide on a four-slot table at the last slot.
    bind keys = ["c", "g", "k", "o"];
    vary map = heap[maps::HashMap[text]](5, maps::empty[text](""));
    vary set = heap[maps::HashSet](5, maps::empty_set());
    vary i = 0;
    cycle i < 4 {
        bind n = maps::put[text](edit(map), keys[i], "v" + keys[i])?;
        bind m = maps::add(edit(set), keys[i])?;
        i <- i + 1;
    }
    match maps::put[text](edit(map), "overflow", "extra") {
        Ok(n) { give Err("accepted extra key"); }
        Err(msg) {}
    }
    show maps::put[text](edit(map), "k", "changed")?;
    show maps::add(edit(set), "k")?;
    when !maps::remove[text](edit(map), "c") { give Err("delete failed"); }
    when !maps::discard(edit(set), "c") { give Err("discard failed"); }
    when maps::contains(set[:], "c") { give Err("discarded key present"); }
    when maps::discard(edit(set), "c") { give Err("repeated discard"); }
    show maps::put[text](edit(map), "", "empty")?;
    show maps::add(edit(set), "")?;
    i <- 1;
    cycle i < 4 {
        show maps::get[text](map[:], keys[i])?;
        when !maps::contains(set[:], keys[i]) { give Err("probe chain broken"); }
        i <- i + 1;
    }
    show maps::get[text](map[:], "")?;
    show maps::count[text](map[:]);
    vary iter = 0;
    vary it = 0;
    vary found = 0;
    cycle found < maps::set_count(set[:]) {
        bind left = maps::next[text](map[:], iter)?;
        bind right = maps::set_next(set[:], it)?;
        when left.value != right.value { give Err("iteration mismatch"); }
        iter <- left.next;
        it <- right.next;
        found <- found + 1;
    }
    show found;
    show random::next(random::seed(1)).state;
    show hash::string("abc");
    match random::below(random::seed(-1), 0) {
        Ok(x) { give Err("accepted bound zero"); }
        Err(msg) {}
    }
    give Ok(0);
}

task strings_test() -> Result[i64, text] {
    bind phrase = strings::from("π☀💡");
    show phrase.length;
    show phrase.octets;
    bind c = strings::next(phrase, 2)?;
    show strings::rune(c.value)?;
    show strings::find(phrase.value, "☀💡");
    show strings::find("abc", "z");
    show strings::find("abc", "");
    show strings::replace("aaaaa", "aa", "b");
    show strings::replace("ab", "", "!");
    show strings::integer(-9223372036854775807 - 1);
    vary fields = ["keep", "", "", ""];
    match strings::split("a-b-c", "-", edit(fields[:2])) {
        Ok(x) { give Err("split exceeded capacity"); }
        Err(msg) {}
    }
    show fields[0];
    show strings::split("::π::::", "::", edit(fields))?;
    show strings::join(fields[:], "|");
    match strings::format("{{{}", fields[:2]) {
        Ok(x) { give Err("accepted surplus format arguments"); }
        Err(msg) {}
    }
    bind sample = "\"a\"\"b\",\"x\ny\"\r\n,";
    bind a = csv::next(sample, 0)?;
    bind b = csv::next(sample, a.next)?;
    bind d = csv::next(sample, b.next)?;
    bind e = csv::next(sample, d.next)?;
    when a.row_end { give Err("unexpected row end"); }
    when !b.row_end { give Err("missing row end"); }
    when d.value != "" { give Err("missing empty field"); }
    when !e.done { give Err("extra field"); }
    when e.value != "" { give Err("missing trailing empty field"); }
    show a.value;
    show b.value;
    match csv::next("\"abc\"x", 0) {
        Ok(x) { give Err("accepted junk after quote"); }
        Err(msg) {}
    }
    bind key = json::get("{\"\\u0061\":2,\"a\":3}", "a")?;
    show key;
    show json::at("[1, [2,3], null]", 1)?;
    match json::get("{\"a\":2,}", "a") {
        Ok(x) { give Err("accepted malformed suffix"); }
        Err(msg) {}
    }
    match json::unquote("\"\\u0000\"") {
        Ok(x) { give Err("embedded NUL in text"); }
        Err(msg) {}
    }
    give Ok(0);
}

task run() -> Result[i64, text] {
    bind one = containers()?;
    bind two = strings_test()?;
    vary n = read();
    cycle n > 0 {
        bind source = input();
        match json::parse(source) {
            Ok(token) { show token; }
            Err(message) { show "!"; }
        }
        n <- n - 1;
    }
    n <- read();
    cycle n > 0 {
        bind value = json::unquote(input())?;
        show json::quote(value);
        n <- n - 1;
    }
    give Ok(0);
}

task main() -> i64 {
    match run() {
        Ok(code) { give code; }
        Err(msg) { show msg; give 1; }
    }
}
'''

expected = ['2', '5', '3', '20', '10', '21', '30', '1',
            '4', '4', '4', '4', 'vg', 'changed', 'vo', 'empty', '4', '4',
            '48271', str((97 * 1000003 + 98) * 1000003 + 99),
            '3', '9', '💡', '1', '-1', '0', 'bba', '!a!b!', str(-(2**63)),
            'keep', '4', '|π||', 'a"b', 'x', 'y', '2', '[2,3]']
valid = ['null', 'true', 'false', '-0.31e+12', '1E-8', '92233720368547758079',
         '[{},[],null,"π💡"]', '{"x": [2, 3.5, {}]}', r'"\u0000"', '[' * 64 + ']' * 64]
invalid = ['', ' ', 'nul', 'true!', '01', '-01', '+1', '1.', '.1', '1e-', '1e',
           'NaN', 'Infinity', '[1,]', '[,1]', '{"a":1,}', '{"a"}', '{x:true}', '[}',
           r'"\x41"', r'"\u00x0"', r'"\uD800"', r'"\uDC00"', r'"\uD800\uD800"',
           '"raw\ttab"', '"', '[' * 65 + ']' * 65]
escaped = ['one 💡', '\t\r\n\b\f"\\/', 'Привет', '\x01\x1f', '😀', '']
inputs = [str(len(valid) + len(invalid)), *('  ' + s + '\t' for s in valid), *invalid,
          str(len(escaped)), *map(json.dumps, escaped)]
expected += valid + ['!'] * len(invalid)

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "stdlib_check.larp"
    src.write_text(source, encoding="utf8")
    for mode in ("c", "larprog"):
        def execute(path, stdin=b""):
            p = sp.run([larc, "run", path, "-O3", f"--compiler={mode}"], cwd=work,
                       input=stdin, capture_output=True, timeout=120)
            assert p.returncode == 0, (mode, path, p.stdout, p.stderr)
            return p.stdout.decode("utf8").splitlines()

        assert execute(root / "examples/containers.larp") == ['2', '2', '1']
        assert execute(root / "examples/strings_csv.larp") == ['{3} π,🌙,', 'π/🌙/']
        assert execute(root / "examples/json.larp") == ['42', 'Moon 🌙', r'"line\u000anext"']
        out = execute(src, ('\n'.join(inputs) + '\n').encode())
        assert out[:len(expected)] == expected, (mode, out, expected)
        assert [json.loads(s) for s in out[len(expected):]] == escaped
