"""Exercise the Tasklog CLI across processes and inspect persisted SQLite state."""
from pathlib import Path
import sqlite3
import subprocess as sp
import sys
import tempfile

driver = Path(sys.argv[1]).resolve()
source = Path(__file__).resolve().parents[2] / "apps/tasklog/main.larp"


def run(*args, status=0, data=""):
    result = sp.run([exe, *args], input=data.encode(), capture_output=True, cwd=work, timeout=15)
    assert result.returncode == status, (args, result)
    if status:
        assert not result.stdout and result.stderr.startswith(b"tasklog: "), result
        return result.stderr.decode().strip()
    assert not result.stderr, result
    return result.stdout.decode().splitlines()


with tempfile.TemporaryDirectory(dir=".") as scratch:
    for mode, opt in [("c", "-O0"), ("larprog", "-O3")]:
        work = Path(scratch).resolve() / mode
        work.mkdir()
        sp.run([driver, "build", source, opt, "--compiler=" + mode], cwd=work,
               check=True, timeout=120)
        exe = work / ("main.exe" if sys.platform == "win32" else "main")
        db = "team tasks.sqlite"
        assert "add TITLE" in run("--help")[0]
        for args in [(), ("remove", "1"), ("add", ""), ("edit", "5"), ("add", "  "),
                     ("add", "a\tb"), ("get", "0"), ("done", "-1"), ("list", "bad"),
                     ("reopen", "9223372036854775808"), ("delete", "1", "extra")]:
            run(db, *args, status=2)
        run(db, "add", "-", data="é" * 513 + "\n", status=2)
        assert not (work / db).exists()
        run(db, "list", status=1)
        assert not (work / db).exists()
        run(":memory:", "add", "temp", status=2)
        run("missing/dir.sqlite", "list", status=1)
        assert run(db, "add", "Review proposal") == ["1"]
        title = "100% О'Брайен 🌍'); DROP TABLE tasklog_v1; --"
        assert run(db, "add", "-", data=title + "\n") == ["2"]
        assert run(db, "find", "%") == ["2\topen\t" + title]
        assert run(db, "find", "_") == ["2\topen\t" + title]
        assert run(db, "find", "' OR 1=1 --") == []
        assert run(db, "done", "2") == ["2"]
        assert run(db, "list") == ["1\topen\tReview proposal"]
        assert run(db, "list", "done") == ["2\tdone\t" + title]
        assert run(db, "stats") == ["open\t1", "done\t1"]
        assert run(db, "edit", "2", "Finalize") == ["2"]
        assert run(db, "get", "2") == ["2\tdone\tFinalize"]
        assert run(db, "reopen", "2") == ["2"]
        assert run(db, "list", "all") == ["1\topen\tReview proposal", "2\topen\tFinalize"]
        con = sqlite3.connect(work / db)
        try:
            assert con.execute("SELECT id,title,status FROM tasklog_v1 ORDER BY id").fetchall() == [
                (1, "Review proposal", "open"), (2, "Finalize", "open")]
            con.execute("BEGIN IMMEDIATE")
            run(db, "delete", "2", status=1)
            con.rollback()
            assert run(db, "get", "2") == ["2\topen\tFinalize"]
        finally:
            con.close()
        assert run(db, "delete", "2") == ["2"]
        for args in [("delete", "2"), ("get", "2"), ("edit", "2", "missing"), ("done", "2")]:
            assert "not found" in run(db, *args, status=1)
        assert run(db, "add", "Next") == ["3"]
        assert run(db, "list", "all") == ["1\topen\tReview proposal", "3\topen\tNext"]
        con = sqlite3.connect(work / db)
        try:
            con.executemany("INSERT INTO tasklog_v1(title) VALUES (?)",
                            ((f"batch {i}",) for i in range(10000)))
            con.commit()
        finally:
            con.close()
        batch = run(db, "find", "batch ")
        assert len(batch) == 10000 and batch[0] == "4\topen\tbatch 0"
        assert batch[-1] == "10003\topen\tbatch 9999"
        broken = work / "broken.db"
        broken.write_bytes(b"not a database")
        run(broken, "add", "test", status=1)
        assert broken.read_bytes() == b"not a database"
