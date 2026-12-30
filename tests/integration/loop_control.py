"""Loop exits through nested blocks, ownership joins and closures."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()
root = Path(__file__).resolve().parents[2]

program = r'''
choice Step { Skip; Stop; Add(i64); }
task decide(i: i64) -> Step {
    when i == 7 { give Step.Stop; }
    when i % 2 == 0 { give Step.Skip; }
    give Step.Add(i);
}
task nested(limit: i64) -> i64 {
    vary owner = heap(1);
    vary i = 0;
    cycle i < limit {
        i <- i + 1;
        vary page = heap(4);
        page[0] <- i;
        vary j = 0;
        cycle j < 20 {
            j <- j + 1;
            bind local = heap(5);
            match decide(j) {
                Skip { continue; }
                Stop { break; }
                Add(n) { owner[0] <- owner[0] + n; }
            }
        }
        when i == 2 { unsafe { continue; } }
        owner[0] <- owner[0] + page[0];
        when i == 4 { break; }
    }
    give owner[0];
}
task consume(flag: bool) -> i64 {
    vary outer = heap(8);
    cycle flag {
        bind next = move(outer);
        break;
    }
    give 3;
}
task scan[T](xs: []T, max: i64) -> i64 {
    vary i = 0;
    cycle i < len(xs) {
        when i == max { break; }
        i <- i + 1;
        continue;
    }
    give i;
}
task main() -> i64 {
    show nested(0);
    show nested(12);
    show consume(true);
    show consume(false);
    bind xs = [1, 2, 3];
    show scan[i64](xs[:], 2);
    bind words = ["abc", "xyz"];
    show scan[text](words[:], 10);
    // Keep contextual names available in expressions.
    bind break = 7;
    bind continue = 8;
    show break + continue;
    vary count = 0;
    cycle count < 4096 {
        bind a = arena(4);
        bind part = alloc(a, 2);
        bind tmp = heap(32);
        count <- count + 1;
        when count < 4000 { continue; } else { break; }
    }
    show count;
    give 0;
}
'''

cases = [
    ("break;", 432),
    ("continue;", 432),
    ("cycle true { break; show 1; }", 309),
    ("cycle true { continue; show 1; }", 309),
    ("cycle true { when true { break; } else { continue; } show 0; }", 309),
    ("bind owner = heap(1); cycle true { free(owner); continue; }", 423),
    ("bind x = heap(1); cycle true { when read() > 0 { bind y = move(x); continue; } break; }", 423),
    ("bind x = heap(1); cycle true { free(x); break; } show x[0];", 411),
    ("bind x = heap(1); cycle true { when read() > 0 { free(x); break; } } free(x);", 411),
    ("bind x = heap(1); cycle true { cycle true { free(x); break; } continue; }", 423),
]

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "jump.larp"

    def run(cmd, *args, status=0):
        p = sp.run([larc, cmd, *args], cwd=work, text=True, capture_output=True, timeout=60)
        assert p.returncode == status, (args, p)
        return p

    for mode in ("--compiler=c", "--compiler=larprog"):
        src.write_text(program)
        for opt in ("-O0", "-O3"):
            out = run("run", src, opt, mode)
            assert out.stdout.splitlines() == ["0", "44", "3", "3", "2", "2", "15", "4000"], out
        if mode == "--compiler=larprog":
            pretty = run("fmt", src).stdout
            src.write_text(pretty)
            assert run("fmt", src).stdout == pretty
            assert run("run", src, "-O3").stdout == out.stdout
        sample = root / "examples/loop_control.larp"
        assert run("run", sample, mode).stdout == "12\n"
        # Both unconditional exits must emit their own cleanup. Falling
        # through to the end of the body cannot release either allocation.
        src.write_text("""
task main() -> i64 {
    vary i = 0;
    cycle true {
        bind owned = heap(8);
        i <- i + 1;
        when i == 1 { continue; }
        break;
    }
    give 0;
}
""")
        run("build", src, mode, "--emit-ir", "-O0")
        ir = src.with_suffix(".ll").read_text()
        release = "call void @lp_local_release(" if "call void @lp_local_release(" in ir else "call void @lp_free("
        assert ir.count(release) == 2, ir
        for code, error in cases:
            src.write_text("task main() -> i64 { " + code + " give 0; }")
            msg = run("check", src, mode, status=1).stderr
            assert f"E{error}" in msg, (mode, code, msg)

    for keyword in ("break", "continue"):
        src.write_text("task main() -> i64 { cycle true { bind f = task() -> i64 { " +
                       keyword + "; }; break; } give 0; }")
        assert "E432" in run("check", src, status=1).stderr
    src.write_text("""
task main() -> i64 {
    bind f = task() -> i64 {
        vary x = 0;
        cycle true {
            x <- x + 1;
            when x < 42 { continue; }
            break;
        }
        give x;
    };
    show f();
    give 0;
}
""")
    assert run("run", src, "-O3").stdout == "42\n"
