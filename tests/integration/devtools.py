"""Exercise editor messages with unsaved Unicode, diagnostics and line hooks."""
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile

larc = Path(sys.argv[1]).resolve()

with tempfile.TemporaryDirectory(dir=".") as scratch:
    work = Path(scratch).resolve()
    src = work / "editor.larp"
    dep = work / "values.larp"
    dep.write_text("// Return the answer.\npub task answer() -> i64 { give 42; }\ntask secret() -> i64 { give 0; }")
    source = "use values;\ntask main() -> i64 {\n    bind n = values::answer();\n    show n;\n    give 0;\n}\n"
    src.write_text(source)
    def run(*options, data=b"", status=0):
        p = sp.run([larc, *options], cwd=work, input=data, capture_output=True, timeout=90)
        assert p.returncode == status, p
        return p

    doc = run("doc", dep).stdout
    assert b"Return the answer." in doc and b"answer()" in doc and b"secret" not in doc
    abi = work / "abi.larp"
    abi.write_text('export "C" task twice(n: i64) -> i64 { give n * 2; }\n'
                   '// pub task hidden() -> i64\nconst Header = "pub task fake()";\n')
    doc = run("doc", abi).stdout
    assert b'export "C" task twice' in doc and b"hidden" not in doc and b"fake" not in doc
    run("lint", src)
    unused = work / "unused.larp"
    unused.write_text("task main() -> i64 { bind unused = 42; give 0; }")
    assert b"W001" in run("lint", unused, status=1).stdout

    p = run("debug", src, data=b"break 4\ncontinue\nstep\ncontinue\n")
    assert p.stdout.strip() == b"42" and b"larc-debug line 4" in p.stderr, p
    p = run("coverage", src)
    assert p.stdout.strip() == b"42" and b"larc-coverage 4 " in p.stderr, p

    uri = src.as_uri()
    ident = {"uri": uri}
    cursor = {"textDocument": ident, "position": {"line": 2, "character": 24}}
    data = bytearray()
    def message(method, params=None, number=None):
        msg = dict(jsonrpc="2.0", method=method, params=params or {})
        if number is not None:
            msg["id"] = number
        body = json.dumps(msg, ensure_ascii=False).encode()
        data.extend(f"Content-Length: {len(body)}\r\n\r\n".encode() + body)

    message("initialize", number=1)
    message("initialized")
    message("textDocument/didOpen", {"textDocument": dict(uri=uri, version=1, text=source)})
    message("textDocument/completion", cursor, 2)
    message("textDocument/hover", cursor, 3)
    message("textDocument/definition", cursor, 4)
    message("textDocument/documentSymbol", {"textDocument": ident}, 5)
    line = '    show "😀"; show missing;'
    message("textDocument/didChange", {"textDocument": dict(uri=uri, version=2),
            "contentChanges": [{"text": "task main() -> i64 {\n" + line + "\n give 0;\n}"}]})
    message("textDocument/didClose", {"textDocument": ident})
    message("shutdown", number=6)
    message("exit")
    result = run("lsp", data=bytes(data))
    assert not result.stderr, result
    responses = {}
    diagnostics = []
    rest = result.stdout
    while rest:
        header, rest = rest.split(b"\r\n\r\n", 1)
        size = int(header.partition(b":")[2])
        msg = json.loads(rest[:size])
        rest = rest[size:]
        if "id" in msg:
            responses[msg["id"]] = msg["result"]
        else:
            diagnostics.append(msg["params"]["diagnostics"])
    assert [s["label"] for s in responses[2]] == ["answer"]
    assert "Return the answer." in responses[3]["contents"]
    assert responses[4]["uri"] == dep.as_uri()
    assert responses[5][0]["name"] == "main"
    assert not diagnostics[0] and not diagnostics[-1]
    error = diagnostics[1][0]
    assert error["code"] == "E302", error
    assert error["range"]["start"]["character"] == len(line.split("missing")[0].encode("utf-16-le")) // 2, error
    assert src.read_text() == source
    assert set(work.glob("*.larp")) == {src, dep, unused, abi}
