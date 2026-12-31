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
    unused.write_text("task main() -> i64 { when true { bind a = 1; } else { bind a = 2; show a; } give 0; }")
    assert run("lint", unused, status=1).stdout.count(b"W001") == 1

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

    message("initialize", {"rootUri": work.as_uri(),
            "capabilities": {"workspace": {"workspaceEdit": {"documentChanges": True}}}}, 1)
    message("initialized")
    message("textDocument/didOpen", {"textDocument": dict(uri=uri, version=1, text=source)})
    message("textDocument/completion", cursor, 2)
    message("textDocument/hover", cursor, 3)
    message("textDocument/definition", cursor, 4)
    message("textDocument/documentSymbol", {"textDocument": ident}, 5)
    guarded = [
        "use values;",
        "task main() -> i64 {",
        '    show "😀 \\"values::answer()"; // values::answer',
        "    show 'a'; show values::answer();",
        "    give 0;",
        "}",
    ]
    def position_in(lines, row, end):
        col = len(lines[row][:end].encode("utf-16-le")) // 2
        return {"textDocument": ident, "position": {"line": row, "character": col}}

    def probe(base, point):
        for offset, request in enumerate(("completion", "hover", "definition")):
            message("textDocument/" + request, point, base + offset)

    message("textDocument/didChange", {"textDocument": dict(uri=uri, version=2),
            "contentChanges": [{"text": "\r\n".join(guarded)}]})
    probe(30, position_in(guarded, 2, guarded[2].index("answer") + 2))
    probe(33, position_in(guarded, 2, len(guarded[2])))
    probe(36, position_in(guarded, 3, guarded[3].index("answer") + 2))
    probe(42, position_in(guarded, 3, guarded[3].index("'a'") + 1))
    message("textDocument/didClose", {"textDocument": ident})
    message("textDocument/didOpen", {"textDocument": dict(uri=uri, version=1, text=source)})
    line = '    show "😀"; show missing;'
    message("textDocument/didChange", {"textDocument": dict(uri=uri, version=2),
            "contentChanges": [{"text": "task main() -> i64 {\n" + line + "\n give 0;\n}"}]})
    sample = [
        "const Count = 5;",
        "record Pair { item: i64; }",
        "task consume(item: i64) -> i64 { give item; }",
        "task main() -> i64 {",
        "    bind p = Pair(2);",
        "    when true {",
        "        bind item = 40;",
        '        show "😀 item"; show item + p.item; // item',
        "        bind f = task() -> i64 { give item + Count; };",
        "        show f();",
        "    } else { bind item = 0; show item; }",
        "    match Result[i64, text].Ok(2) {",
        "        Ok(item) { show item; }",
        "        Err(item) { show item; }",
        "    }",
        "    give 0;",
        "}",
    ]
    message("textDocument/didChange", {"textDocument": dict(uri=uri, version=3),
            "contentChanges": [{"text": "\r\n".join(sample)}]})
    for stale in (2, 3):
        message("textDocument/didChange", {"textDocument": dict(uri=uri, version=stale),
                "contentChanges": [{"text": "task main() -> i64 { give false; }"}]})
    char = len(sample[7].split("show item")[0].encode("utf-16-le")) // 2 + 5
    selected = {"textDocument": ident, "position": {"line": 7, "character": char}}
    message("textDocument/references", dict(selected, context={"includeDeclaration": True}), 7)
    message("textDocument/references", dict(selected, context={"includeDeclaration": False}), 8)
    message("textDocument/prepareRename", selected, 9)
    message("textDocument/rename", dict(selected, newName="counter"), 10)
    message("textDocument/definition", selected, 11)
    # This would still type check, but Count in the lambda would refer to the local.
    for number, name in enumerate(("Count", "p", "bad name", "when"), 12):
        message("textDocument/rename", dict(selected, newName=name), number)
    message("textDocument/prepareRename", dict(selected, position={"line": 7, "character": char + 9}), 16)
    message("textDocument/rename", dict(selected, position={"line": 2, "character": 13},
                                        newName="input_value"), 17)
    message("textDocument/rename", dict(selected, position={"line": 12, "character": 12},
                                        newName="amount"), 18)
    message("textDocument/definition", dict(selected, position={"line": 7, "character": char + 9}), 19)
    message("textDocument/hover", selected, 20)
    # A late type error after semantic resolution invalidates all links.
    sample[-2] = "    give true;"
    message("textDocument/didChange", {"textDocument": dict(uri=uri, version=4),
            "contentChanges": [{"text": "\r\n".join(sample)}]})
    message("textDocument/prepareRename", selected, 21)
    fmt = dict(textDocument=ident, options={"tabSize": 4, "insertSpaces": True})
    for number, content in enumerate([
        'task main() -> i64 {\r\n\tshow "🌍";  \r\n    give 0;\r\n}',
        'task main() -> i64 {\r\n    show "🌍";\r\n    give 0;\r\n}\r\n',
        'task main() -> i64 {\n show "unfinished',
    ], 22):
        message("textDocument/didChange", {"textDocument": dict(uri=uri, version=number),
                "contentChanges": [{"text": content}]})
        message("textDocument/formatting", fmt, number)
    broken = ['use values;', 'task main() -> i64 { show "values::answer']
    message("textDocument/didChange", {"textDocument": dict(uri=uri, version=25),
            "contentChanges": [{"text": "\n".join(broken)}]})
    probe(39, position_in(broken, 1, len(broken[1])))
    message("textDocument/didClose", {"textDocument": ident})
    # One unopened importer, two aliases, a same-named export in a different
    # module and a stale on-disk implementation of the open dependency.
    peer = work / "peer.larp"
    peer.write_text("use values as a; use values as b;\n"
                    "task pair() -> i64 { give a::current() + b::current(); }\n")
    (work / "nested").mkdir()
    shadow = work / "nested" / "values.larp"
    shadow.write_text("pub task current() -> i64 { give 0; }")
    sibling = work / "other.larp"
    sibling.write_text("use nested.values; task test() -> i64 { give values::current(); }")
    nested = work / "nested" / "consumer.larp"
    nested.write_text("use values; pub task read_value() -> i64 { give values::current(); }")
    app = work / "app.larp"
    app.write_text("use nested.consumer; task main() -> i64 { give consumer::read_value(); }")
    modified = ["use values as lib;", "task main() -> i64 {",
                '    show "😀 lib::current"; show lib::current(); // lib::current', "    give 0;", "}"]
    point = position_in(modified, 2, modified[2].index("current()") + 2)
    definition = dict(textDocument=dict(uri=dep.as_uri()), position={"line": 1, "character": 11})
    def references(number, selection, include=True):
        message("textDocument/references", dict(selection, context={"includeDeclaration": include}), number)

    message("textDocument/didOpen", {"textDocument": dict(uri=uri, version=1, text="\r\n".join(modified))})
    references(50, point)
    revision = "// 😀\r\npub task current() -> i64 { give 55; }"
    message("textDocument/didOpen", {"textDocument": dict(uri=dep.as_uri(), version=1, text=revision)})
    references(51, point)
    references(52, definition, False)
    message("textDocument/definition", point, 53)
    message("textDocument/didChange", {"textDocument": dict(uri=dep.as_uri(), version=2),
            "contentChanges": [{"text": revision.replace("55", "false")}]})
    references(54, point)
    message("textDocument/didChange", {"textDocument": dict(uri=dep.as_uri(), version=3),
            "contentChanges": [{"text": revision}]})
    references(55, point)
    # nested/consumer.larp also resolves values to nested/values.larp when
    # checked by itself. A text edit would silently change one of its targets.
    message("textDocument/rename", dict(point, newName="latest"), 57)
    message("textDocument/didClose", {"textDocument": dict(uri=dep.as_uri())})
    references(56, point)
    message("textDocument/didClose", {"textDocument": ident})
    message("shutdown", number=6)
    message("exit")
    result = run("lsp", data=bytes(data))
    assert not result.stderr, result
    responses = {}
    rejected = {}
    diagnostics = []
    rest = result.stdout
    while rest:
        header, rest = rest.split(b"\r\n\r\n", 1)
        size = int(header.partition(b":")[2])
        msg = json.loads(rest[:size])
        rest = rest[size:]
        if "error" in msg:
            rejected[msg["id"]] = msg["error"]
        elif "id" in msg:
            responses[msg["id"]] = msg["result"]
        else:
            diagnostics.append(msg["params"]["diagnostics"])
    assert [s["label"] for s in responses[2]] == ["answer"]
    assert "Return the answer." in responses[3]["contents"]
    assert responses[4]["uri"] == dep.as_uri()
    assert responses[5][0]["name"] == "main"
    assert responses[1]["capabilities"]["referencesProvider"]
    assert responses[1]["capabilities"]["renameProvider"]["prepareProvider"]
    for base in (30, 33, 39, 42):
        assert responses[base] == [], (base, responses[base])
        assert responses[base + 1] is None and responses[base + 2] is None, base
    assert responses[36] == responses[2] and responses[37] == responses[3] and responses[38] == responses[4]
    assert all(not d for d in diagnostics[:3]), diagnostics
    diagnostics = diagnostics[3:]
    assert not diagnostics[2], diagnostics
    assert [s["range"]["start"]["line"] for s in responses[7]] == [6, 7, 8]
    assert responses[8] == responses[7][1:]
    assert responses[9] == responses[7][1]["range"]
    assert responses[9]["start"]["character"] == char
    change, = responses[10]["documentChanges"]
    assert change["textDocument"] == {"uri": uri, "version": 3}
    assert change["edits"] == [dict(range=s["range"], newText="counter") for s in responses[7]]
    assert responses[11] == responses[7][0]
    assert set(rejected) == {12, 13, 14, 15, 57}, rejected
    assert "ambiguous" in rejected[57]["message"], rejected
    assert responses[16] is None
    param_edits = responses[17]["documentChanges"][0]["edits"]
    assert [s["range"]["start"]["line"] for s in param_edits] == [2, 2]
    arm_edits = responses[18]["documentChanges"][0]["edits"]
    assert [s["range"]["start"]["line"] for s in arm_edits] == [12, 12]
    assert responses[19] is None
    assert responses[20]["contents"]["value"] == "bind item"
    assert responses[21] is None and diagnostics[3][0]["code"] == "E301"
    assert responses[1]["capabilities"]["documentFormattingProvider"]
    assert [edit["newText"] for edit in responses[22]] == ["    ", "", "\r\n"], responses[22]
    assert responses[22][1]["range"] == {
        "start": {"line": 1, "character": 11}, "end": {"line": 1, "character": 13}}
    assert responses[23] == responses[24] == []
    assert not diagnostics[0] and not diagnostics[-1]
    error = diagnostics[1][0]
    assert error["code"] == "E302", error
    assert error["range"]["start"]["character"] == len(line.split("missing")[0].encode("utf-16-le")) // 2, error
    assert src.read_text() == source
    assert responses[50] == responses[54] == responses[56] == []
    assert responses[51] == responses[55]
    assert [r["uri"] for r in responses[51]] == [uri, nested.as_uri(), peer.as_uri(), peer.as_uri(), dep.as_uri()]
    assert responses[52] == responses[51][:-1]
    assert responses[53] == responses[51][-1]
    assert responses[53]["range"]["start"] == {"line": 1, "character": 9}
    assert responses[51][0]["range"]["start"]["character"] == point["position"]["character"] - 2
    assert "current" not in dep.read_text()
    assert set(work.glob("*.larp")) == {src, dep, unused, abi, peer, sibling, app}

    # Test the edit as a client: apply every returned range, recheck and
    # execute the result, and ensure the server never wrote to disk itself.
    for versioned in (True, False):
        project = work / ("versioned" if versioned else "legacy")
        project.mkdir()
        lib = project / "api.larp"
        client = project / "main.larp"
        importer = project / "other.larp"
        lib_source = ('pub task current() -> i64 { give 21; }\r\npub const Reserved = 5;\r\n'
                      'pub record Number { value: i64; }\r\npub choice Status { Ready; Empty; }\r\n'
                      'pub trait HasValue { value: i64; }\r\n')
        lib.write_bytes(lib_source.encode())
        importer.write_bytes(b"use api as a; use api as b;\r\npub task double() -> i64 { "
                             b"give a::current() + b::current(); }\r\n")
        client.write_text("invalid disk buffer")
        opened_source = ('use api; use other;\r\ntask main() -> i64 {\r\n'
                         '    show "😀 current"; show api::current(); // current\r\n'
                         '    show other::double();\r\n'
                         '    bind s = api::Status.Ready;\r\n'
                         '    bind n = api::Number(api::Reserved); show get[api::Number](n);\r\n'
                         '    give 0;\r\n}\r\n'
                         'task get[T: api::HasValue](x: T) -> i64 { give x.value; }')
        data.clear()
        message("initialize", {"rootUri": project.as_uri(),
                "capabilities": {"workspace": {"workspaceEdit": {"documentChanges": versioned}}}}, 1)
        uri = client.as_uri()
        ident = {"uri": uri}
        message("textDocument/didOpen", {"textDocument": dict(uri=uri, version=17, text=opened_source)})
        lines = opened_source.splitlines()
        point = position_in(lines, 2, lines[2].index("current()") + 1)
        message("textDocument/prepareRename", point, 2)
        message("textDocument/rename", dict(point, newName="exported_value"), 3)
        message("textDocument/rename", dict(point, newName="Reserved"), 4)
        message("textDocument/rename", dict(point, newName="main"), 7)
        exports = ("Reserved", "Number", "Status", "HasValue")
        if versioned:
            # Start from declarations in an unsaved module, including a type
            # used both as a constructor and as a generic type argument.
            ident = {"uri": lib.as_uri()}
            revision = "// pending\r\n" + lib_source
            message("textDocument/didOpen", {"textDocument": dict(ident, version=9, text=revision)})
            for idx, name in enumerate(exports, 2):
                lines = revision.splitlines()
                target = position_in(lines, idx, lines[idx].index(name))
                message("textDocument/rename", dict(target, newName=name + "V2"), idx + 10)
            message("textDocument/didClose", {"textDocument": ident})
            external = (work / "external.larp").as_uri()
            message("textDocument/didOpen", {"textDocument": dict(uri=external, version=1,
                    text="use versioned.api; task test() -> i64 { give api::current(); }")})
            message("textDocument/rename", dict(point, newName="external_edit"), 8)
            message("textDocument/didClose", {"textDocument": {"uri": external}})
        message("textDocument/didOpen", {"textDocument": dict(uri=importer.as_uri(), version=1,
                text="use api; task bad() -> i64 { give api::current() + false; }")})
        message("textDocument/rename", dict(point, newName="broken_importer"), 5)
        message("shutdown", number=6)
        message("exit")
        rest = run("lsp", data=bytes(data)).stdout
        replies = {}
        while rest:
            header, rest = rest.split(b"\r\n\r\n", 1)
            size = int(header.partition(b":")[2])
            msg = json.loads(rest[:size])
            rest = rest[size:]
            if "id" in msg:
                replies[msg["id"]] = msg
        assert replies[2]["result"]["start"]["character"] == point["position"]["character"] - 1
        assert all("error" in replies[key] for key in (4, 5, 7)), replies
        response = replies[3]["result"]
        if versioned:
            assert "outside the workspace" in replies[8]["error"]["message"], replies[8]
            for key, name in enumerate(exports, 12):
                changes = replies[key]["result"]["documentChanges"]
                assert {e["textDocument"]["uri"]: (e["textDocument"]["version"], len(e["edits"]))
                        for e in changes} == {uri: (17, 2 if name == "Number" else 1), lib.as_uri(): (9, 1)}
                assert all(edit["newText"] == name + "V2" for e in changes for edit in e["edits"])
            changes = response["documentChanges"]
            assert {e["textDocument"]["uri"]: e["textDocument"]["version"] for e in changes} == {
                uri: 17, lib.as_uri(): None, importer.as_uri(): None}
            edits = {e["textDocument"]["uri"]: e["edits"] for e in changes}
        else:
            edits = response["changes"]
        assert client.read_text() == "invalid disk buffer" and lib.read_bytes() == lib_source.encode()
        assert len(edits) == 3 and len(edits[importer.as_uri()]) == 2
        for path in (client, lib, importer):
            contents = opened_source if path == client else path.read_bytes().decode()
            rows = contents.splitlines(keepends=True)
            for change in reversed(edits[path.as_uri()]):
                start, end = (change["range"][key] for key in ("start", "end"))
                idx = start["line"]
                raw = rows[idx].encode("utf-16-le")
                a, b = 2 * start["character"], 2 * end["character"]
                assert raw[a:b].decode("utf-16-le") == "current"
                rows[idx] = (raw[:a] + change["newText"].encode("utf-16-le") + raw[b:]).decode("utf-16-le")
            path.write_bytes("".join(rows).encode())
        assert run("run", client).stdout.decode().splitlines() == ["😀 current", "21", "42", "5"]
