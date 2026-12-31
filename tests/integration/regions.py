"""A callee must not release values published through caller-owned storage."""
from pathlib import Path
import subprocess as sp
import sys
import tempfile

driver = Path(sys.argv[1]).resolve()
with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    (work / "bridge.c").write_text("""
static void *slot;
void remember(void *p) { slot = p; }
void *destination(void) { return slot; }
""")
    src = work / "regions.larp"
    src.write_text("""
extern "C" task remember(p: *text) -> void;
extern "C" task destination() -> *text;
task send(x: text) -> i64 {
    bind value = x + "!";
    unsafe {
        bind p = destination();
        *p <- value;
    }
    give 0;
}
task relay(x: text) -> i64 {
    give send(x + "?");
}
task indirect(x: text) -> i64 {
    bind tmp = x + ".";
    bind f = task() -> i64 { give 1; };
    give len(tmp) + f();
}
record Message { body: text; }
task save(p: *text, x: text) -> i64 {
    unsafe { *p <- x + "!"; }
    give 0;
}
task publish(p: *Message, x: text) -> i64 {
    unsafe { *p <- Message(x + "?"); }
    give 0;
}
task install(p: *Closure[i64], n: i64) -> i64 {
    unsafe { *p <- task() -> i64 { give n; }; }
    give 0;
}
task scalar(p: *i64, x: text) -> i64 {
    bind tmp = x + ".";
    unsafe { *p <- len(tmp); }
    give 0;
}
task main() -> i64 {
    vary msg = "";
    vary rec = Message("");
    vary f = task() -> i64 { give 0; };
    vary n = 0;
    bind a = save(&msg, "abc");
    bind b = publish(&rec, "def");
    bind c = install(&f, 42);
    bind d = scalar(&n, "xyz");
    show msg; show rec.body; show f(); show n;
    unsafe { remember(&msg); }
    bind sent = relay("via C");
    show msg;
    show indirect("ok");
    give 0;
}
""")
    for opt in ("-O0", "-O3"):
        sp.run([driver, "build", src, "--link", "bridge.c", opt, "--emit-ir"],
               cwd=work, check=True, timeout=90)
        ir = src.with_suffix(".ll").read_text()
        bodies = [f.split("\n}", 1)[0] for f in ir.split("define internal ")[1:]]
        writers = [f for f in bodies if "call ptr @lp_concat" in f or
                   ("ptr %p" in f.split(")", 1)[0] and "call ptr @lp_env" in f)]
        assert len(writers) == 7, writers
        # Scalar storage and the unrelated local closure both allow cleanup.
        local = [f for f in writers if "call i64 @lp_chars" in f]
        assert len(local) == 2, local
        for body in writers:
            assert ("call void @lp_reset" in body) == (body in local), body
        exe = src.with_suffix(".exe" if sys.platform == "win32" else "")
        result = sp.run([exe], cwd=work, text=True, capture_output=True, timeout=15)
        assert result.returncode == 0 and not result.stderr, result
        assert result.stdout.splitlines() == ["abc!", "def?", "42", "4", "via C?!", "4"], result

    # Compile separately so only this program has a closure that can publish.
    src.write_text("""
extern "C" task remember(p: *text) -> void;
extern "C" task destination() -> *text;
task send[T](value: T, depth: i64) -> i64 {
    when depth > 0 { give send[T](value, depth - 1); }
    unsafe {
        bind p = destination();
        *p <- value;
    }
    give 0;
}
task relay(x: text) -> i64 {
    bind publish = task(value: text) -> i64 { give send[text](value, 2); };
    give publish(x + "!");
}
record Sink[T] { write: Closure[i64, T]; }
task via_field(x: text) -> i64 {
    bind sink = Sink[text](task(v: text) -> i64 { give send[text](v, 1); });
    give sink.write(x + "?");
}
task isolated(x: text) -> i64 {
    bind n = len(x + ".");
    bind plus = task(v: i64) -> i64 { give v + 1; };
    give plus(n);
}
task main() -> i64 {
    vary msg = "";
    unsafe { remember(&msg); }
    bind sent = relay("closure");
    show msg;
    bind second = via_field("field");
    show msg;
    show isolated("abc");
    give 0;
}
""")
    sp.run([driver, "build", src, "--link", "bridge.c", "-O3", "--emit-ir"],
           cwd=work, check=True, timeout=90)
    ir = src.with_suffix(".ll").read_text()
    bodies = [f.split("\n}", 1)[0] for f in ir.split("define internal ")[1:]]
    allocators = [f for f in bodies if "call ptr @lp_concat" in f]
    assert len(allocators) == 3, allocators
    for body in allocators:
        assert ("call void @lp_reset" in body) == ("call i64 @lp_chars" in body), body
    result = sp.run([exe], cwd=work, text=True, capture_output=True, timeout=15)
    assert (result.returncode, result.stdout, result.stderr) == (0, "closure!\nfield?\n5\n", ""), result
