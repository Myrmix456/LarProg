"""Use only local temporary databases, including a Python interoperability check."""
import os
from pathlib import Path
import sqlite3
import subprocess as sp
import sys
import tempfile

root = Path(__file__).resolve().parents[2]
larc = Path(sys.argv[1]).resolve()


def run(path, *flags):
    p = sp.run([larc, "run", path, "-O2", *flags], capture_output=True,
               cwd=work, timeout=120)
    assert p.returncode == 0 and not p.stderr, p
    return p.stdout.decode("utf8").splitlines()


with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    example = root / "examples/sqlite.larp"
    assert run(example) == ["42", "О'Брайен"]
    sample = work / "storage.larp"
    sample.write_text("""
use std.sqlite as db;

task check() -> Result[i64, text] {
    bind conn = db::open("demo.db")?;
    bind created = db::execute(conn, "CREATE TABLE items (id INTEGER PRIMARY KEY, label TEXT, empty TEXT)")?;
    match db::execute(conn, "DELETE FROM items; DROP TABLE items") {
        Ok(x) { give Err("accepted multiple statements"); }
        Err(msg) {}
    }
    bind add = db::prepare(conn, "INSERT INTO items VALUES (?1, ?2, ?3)")?;
    match db::close(conn) {
        Ok(x) { give Err("closed busy connection"); }
        Err(msg) {}
    }
    match db::bind_i64(add, 0, 7) {
        Ok(x) { give Err("accepted parameter 0"); }
        Err(msg) {}
    }
    bind a = db::bind_i64(add, 1, -9223372036854775807 - 1)?;
    bind b = db::bind_text(add, 2, input())?;
    bind c = db::bind_null(add, 3)?;
    bind inserted = db::step(add)?;
    when inserted { give Err("INSERT returned a row"); }
    match db::step(add) {
        Ok(x) { give Err("stepped after DONE"); }
        Err(msg) {}
    }
    bind finished = db::finish(add)?;
    bind query = db::prepare(conn, "SELECT *, CAST(x'ff' AS TEXT), char(0) FROM items")?;
    match db::step(add) {
        Ok(x) { give Err("reused stale statement"); }
        Err(msg) {}
    }
    bind row = db::step(query)?;
    when !row { give Err("missing row"); }
    show db::get_i64(query, 0)?;
    bind text_value = db::get_text(query, 1)?;
    bind empty = db::is_null(query, 2)?;
    when !empty { give Err("unexpected value"); }
    match db::get_i64(query, 1) {
        Ok(x) { give Err("coerced text"); }
        Err(msg) {}
    }
    match db::get_text(query, 3) {
        Ok(x) { give Err("accepted malformed text"); }
        Err(msg) {}
    }
    match db::get_text(query, 4) {
        Ok(x) { give Err("accepted NUL"); }
        Err(msg) {}
    }
    match db::is_null(query, 5) {
        Ok(x) { give Err("accepted absent column"); }
        Err(msg) {}
    }
    bind done = db::step(query)?;
    when done { give Err("unexpected row"); }
    bind stop = db::finish(query)?;
    bind closed = db::close(conn)?;
    show text_value;
    match db::close(conn) {
        Ok(x) { give Err("closed stale handle"); }
        Err(msg) {}
    }
    give Ok(0);
}

task main() -> i64 {
    match check() {
        Ok(code) { give code; }
        Err(msg) { show msg; give 1; }
    }
}
""", encoding="utf8")
    sp.run([larc, "build", sample, "-O3"], check=True, cwd=work, timeout=120)
    payload = "☃'); DROP TABLE items; --"
    exe = work / ("storage.exe" if os.name == "nt" else "storage")
    p = sp.run([exe], cwd=work, input=(payload + "\n").encode(), capture_output=True,
               timeout=15)
    assert p.returncode == 0 and not p.stderr, p
    assert p.stdout.decode("utf8").splitlines() == [str(-2**63), payload]
    con = sqlite3.connect(work / "demo.db")
    try:
        assert con.execute("SELECT * FROM items").fetchall() == [(-2**63, payload, None)]
    finally:
        con.close()
