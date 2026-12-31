"""LarProg documents, static analysis and an LSP 3.x server over stdio."""
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
from typing import NamedTuple
from urllib.parse import urlsplit
from urllib.request import url2pathname

DRIVER = Path(sys.argv[1])
CHECKER = DRIVER.with_name("larc-check" + DRIVER.suffix)
LIB = Path(__file__).resolve().parents[1] / "std"
KEYWORDS = "task pub bind vary give show when else cycle break continue match choice record trait unsafe use const".split()
# String literals (including the C ABI marker) are blanked before matching.
DECL = re.compile(r'\b(?:(pub|export)\s+)?(task|record|choice|trait|const|bind|vary)\s+([A-Za-z_]\w*)')
# Comments and literals end at the line boundary even while typing. Track
# whether a quote closed so a cursor just after it is back in code.
HIDE = re.compile(r"""//[^\r\n]*|(?P<quote>["'])(?:\\[^\r\n]?|(?!(?P=quote))[^\\\r\n])*(?P<closed>(?P=quote))?""")
IMPORT = re.compile(r"\buse\s+(\w+(?:\.\w+)*)(?:\s+as\s+(\w+))?\s*;")
DIAG = re.compile(r"^(.+):(\d+):(\d+): (E\d+) (.+)$")
SYMBOL = {"task": 12, "record": 23, "choice": 10, "trait": 11, "const": 14, "bind": 13, "vary": 13}
COMPLETION = {"task": 3, "record": 22, "choice": 13, "trait": 8, "const": 21, "bind": 6, "vary": 6}


def mask(text):
    return HIDE.sub(lambda m: " " * len(m[0]), text)


def pos(line, ch):
    return {"line": line, "character": ch}


def units(text):
    return len(text.encode("utf-16-le")) // 2


def span(line, start, size):
    return {"start": pos(line, start), "end": pos(line, start + size)}


def symbols(text):
    hidden = mask(text)
    lines = text.split("\n")
    for match in DECL.finditer(hidden):
        pub, kind, name = match.groups()
        start = match.start(3)
        row = text.count("\n", 0, start)
        col = units(text[text.rfind("\n", 0, start) + 1:start])
        stop = re.search("[;{]", hidden[match.end():])
        end = match.end() + stop.start() if stop else match.end()
        signature = " ".join(text[match.start():end].split())
        if kind in ("record", "choice", "trait") and hidden[end:end+1] == "{":
            closing = hidden.find("}", end)
            if closing >= 0:
                signature += " " + " ".join(text[end:closing+1].split())
        comment = []
        n = row - 1
        while n >= 0 and lines[n].lstrip().startswith("//"):
            comment.append(lines[n].lstrip().lstrip("/").strip())
            n -= 1
        yield dict(name=name, kind=kind, public=bool(pub),
                   range=span(row, col, len(name)), offset=start,
                   signature=signature, doc="\n".join(reversed(comment)))


class Link(NamedTuple):
    node: int
    target: int
    offset: int
    name: str
    kind: str
    lead: int


def links(output, source):
    rows = output.decode("utf8").splitlines()
    if not rows or rows[0] != "LPREF1" or (len(rows)-1) % 6:
        raise ValueError("unexpected larc-check reference format")
    result = {}
    for i in range(1, len(rows), 6):
        node, target, offset, name, kind, lead = rows[i:i+6]
        item = Link(int(node), int(target), int(offset), name, kind, int(lead))
        if not name or not source.startswith(name.encode("ascii"), item.offset):
            raise ValueError("source and compiler positions disagree")
        result[item.node] = item
    return result


def ranges(text, sites):
    # Convert byte offsets in a single pass, even for long generated lines.
    raw = text.encode("utf8")
    prev = row = column = 0
    for item in sorted(sites, key=lambda x: x.offset):
        chunk = raw[prev:item.offset]
        if b"\n" in chunk:
            row += chunk.count(b"\n")
            column = 0
            chunk = chunk.rsplit(b"\n", 1)[1]
        column += units(chunk.decode("utf8"))
        yield span(row, column, len(item.name))
        prev = item.offset


def warnings(text, index):
    used = {s.target for s in index.values() if s.node != s.target}
    unused = [s for s in index.values() if s.kind == "binding" and s.node == s.target
              and s.node not in used and not s.name.startswith("_") and s.lead in (267, 268)]
    unused.sort(key=lambda s: s.offset)
    for symbol, location in zip(unused, ranges(text, unused)):
        yield {"range": location, "severity": 2, "code": "W001",
               "message": f"Unused binding {symbol.name}", "source": "larc"}


def run_buffer(path, text, prefix, flags=()):
    # The temporary sibling keeps relative imports intact without writing
    # changes into the editor's file. Never execute a workspace program.
    with tempfile.TemporaryDirectory() as work:
        copy = tempfile.NamedTemporaryFile(dir=path.parent, suffix=".larp", delete=False)
        source = Path(copy.name)
        try:
            with copy:
                copy.write(text.encode("utf8"))
            result = sp.run([*prefix, source, *flags], cwd=work, stdin=sp.DEVNULL,
                            capture_output=True, timeout=30)
            return source, result
        finally:
            source.unlink(missing_ok=True)


def format_document(path, text):
    """Translate larc fmt's indentation and trailing whitespace to small edits."""
    if not text or re.search(r"\r(?!\n)", text):
        return []
    _, result = run_buffer(path, text, [DRIVER, "fmt"])
    if result.returncode or result.stderr:
        return []
    formatted = result.stdout.decode("utf8").replace("\r\n", "\n")
    if not formatted.endswith("\n"):
        return []
    old = text.removesuffix("\n").split("\n")
    new = formatted[:-1].split("\n")
    if len(old) != len(new):
        return []
    # Keep every existing line ending. Use the first one for an added EOF.
    eol = "\r\n" if text.partition("\n")[0].endswith("\r") else "\n"
    edits = []
    for row, (original, target) in enumerate(zip(old, new)):
        original = original.removesuffix("\r")
        body = original.strip(" \t")
        # Fail closed if a newer formatter or a truncated stream changes
        # anything besides edge whitespace, including comments and literals.
        if target.strip(" \t") != body:
            return []
        suffix = eol if row == len(old)-1 and not text.endswith("\n") else ""
        if original == target and not suffix:
            continue
        if not body:
            edits.append(dict(range=span(row, 0, len(original)), newText=target + suffix))
            continue
        left, updated = original.index(body), target.index(body)
        if original[:left] != target[:updated]:
            edits.append(dict(range=span(row, 0, left), newText=target[:updated]))
        tail = original[left + len(body):]
        replacement = target[updated + len(body):] + suffix
        if tail != replacement:
            edits.append(dict(range=span(row, left + units(body), len(tail)), newText=replacement))
    return edits


def analyze(path, text):
    flags = ["--std", LIB, "--references"]
    if not re.search(r"\btask\s+main\s*\(", mask(text)):
        flags.append("--lib")
    source, result = run_buffer(path, text, [CHECKER], flags)
    if not result.returncode:
        index = links(result.stdout, text.encode("utf8"))
        return index, list(warnings(text, index))
    # A failed type or ownership check may follow a partial reference stream.
    error = (result.stderr or result.stdout).decode("utf8", "replace").splitlines()
    message = next((line for line in error if DIAG.match(line)), "Compiler check failed")
    diag = {"range": span(0, 0, 1), "severity": 1, "message": message, "source": "larc"}
    match = DIAG.match(message)
    if match and Path(match[1]) == source:
        row = int(match[2]) - 1
        line = text.split("\n")[row]
        start = units(line.encode("utf8")[:int(match[3])-1].decode("utf8", "replace"))
        diag.update(range=span(row, start, 1), code=match[4], message=match[5])
    return None, [diag]


def at_position(text, position, index):
    lines = text.split("\n")
    row, col = position["line"], position["character"]
    if row < 0 or col < 0 or row >= len(lines) or col > units(lines[row]):
        return None
    left = lines[row].encode("utf-16-le")[:2 * col].decode("utf-16-le")
    offset = sum(len(line.encode("utf8")) + 1 for line in lines[:row]) + len(left.encode("utf8"))
    return next((s for s in index.values() if s.offset <= offset <= s.offset + len(s.name)), None)


def refactor(method, params, path, text, index, item, version, versioned):
    uri = params["textDocument"]["uri"]
    if method == "textDocument/references":
        if item is None:
            return []
        include = params["context"]["includeDeclaration"]
        refs = [s for s in index.values() if s.target == item.target and (include or s.node != s.target)]
        return [dict(uri=uri, range=r) for r in ranges(text, refs)]
    supported = item and item.kind in ("binding", "parameter", "payload")
    if method == "textDocument/prepareRename":
        return next(ranges(text, [item])) if supported else None
    if not supported:
        raise ValueError("select a checked local variable, parameter or pattern binding")
    name = params["newName"]
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", name) or name == "_":
        raise ValueError("invalid LarProg identifier")
    sites = sorted((s for s in index.values() if s.target == item.target), key=lambda s: s.offset)
    original = text.encode("utf8")
    updated = bytearray()
    expected = {}
    start = 0
    for site in sites:
        updated.extend(original[start:site.offset])
        expected[site.node] = site._replace(offset=len(updated), name=name)
        updated.extend(name.encode("ascii"))
        start = site.offset + len(site.name)
    updated.extend(original[start:])
    # Type checks alone cannot detect accidental capture of a same-typed
    # reference. Verify every previous node still resolves to its declaration.
    after, issues = analyze(path, updated.decode("utf8"))
    if after is None:
        raise ValueError(issues[0]["message"])
    if index.keys() != after.keys() or any(
        after[node] != expected.get(node, old._replace(offset=after[node].offset))
        for node, old in index.items()
    ):
        raise ValueError("rename changes the meaning of another reference")
    edits = [dict(range=r, newText=name) for r in ranges(text, sites)]
    if versioned:
        return {"documentChanges": [dict(textDocument=dict(uri=uri, version=version), edits=edits)]}
    return {"changes": {uri: edits}}


def documents(path, text):
    print(f"# {path.stem}\n")
    for s in symbols(text):
        if s["public"]:
            print("## " + s["name"] + "\n\n" + s["doc"] + "\n\n" +
                  chr(96)*3 + "larp\n" + s["signature"] + "\n" + chr(96)*3 + "\n")


def file_path(uri):
    url = urlsplit(uri)
    if url.scheme != "file" or url.netloc not in ("", "localhost"):
        raise ValueError("expected local file URI")
    return Path(url2pathname(url.path)).resolve()


def send(**msg):
    data = json.dumps(dict(jsonrpc="2.0", **msg)).encode()
    sys.stdout.buffer.write(f"Content-Length: {len(data)}\r\n\r\n".encode() + data)
    sys.stdout.buffer.flush()


def read_message():
    size = None
    while True:
        line = sys.stdin.buffer.readline(8192)
        if not line:
            return None
        if line.strip() == b"":
            break
        if line.lower().startswith(b"content-length:"):
            size = int(line.partition(b":")[2])
    if not size or not 0 < size <= 64 * 1024 * 1024:
        raise ValueError("invalid Content-Length")
    return json.loads(sys.stdin.buffer.read(size))


def lookup(path, data, position, opened):
    line = data.split("\n")[position["line"]]
    left = line.encode("utf-16-le")[:2 * position["character"]].decode("utf-16-le", "ignore")
    for token in HIDE.finditer(line):
        if token.start() > len(left):
            break
        if len(left) < token.end() or (len(left) == token.end() and not token["closed"]):
            return None, "", []
    before = re.search(r"(?:(\w+)::)?(\w*)$", left)
    word = before[2] + re.match(r"\w*", line[len(left):])[0]
    alias = before[1]
    if alias:
        for item in IMPORT.finditer(mask(data)):
            parts = item[1].split(".")
            if alias == (item[2] or parts[-1]):
                std = parts[0] == "std" and len(parts) > 1
                base = LIB if std else path.parent
                dep = base.joinpath(*(parts[1:] if std else parts)).with_suffix(".larp")
                uri = dep.as_uri()
                contents = opened[uri] if uri in opened else dep.read_text(encoding="utf8")
                return uri, word, [s for s in symbols(contents) if s["public"]]
        return path.as_uri(), word, []
    return path.as_uri(), word, list(symbols(data))


def handle(method, p, opened, checked, versioned):
    if method == "initialize":
        return {"capabilities": {"textDocumentSync": 1, "hoverProvider": True,
                "documentSymbolProvider": True, "definitionProvider": True, "referencesProvider": True,
                "documentFormattingProvider": True,
                "renameProvider": {"prepareProvider": True},
                "completionProvider": {"triggerCharacters": [":"]}}}
    if not method.startswith("textDocument/"):
        return None
    doc = p["textDocument"]
    uri = doc["uri"]
    path = file_path(uri)
    if method.endswith("/didClose"):
        opened.pop(uri, None)
        checked.pop(uri, None)
        send(method="textDocument/publishDiagnostics", params=dict(uri=uri, diagnostics=[]))
        return
    if method.endswith(("/didOpen", "/didChange")):
        version = doc.get("version")
        previous, _ = checked.get(uri, (None, None))
        if (method.endswith("/didChange") and previous is not None
                and version is not None and version <= previous):
            return
        data = doc["text"] if "text" in doc else p["contentChanges"][-1]["text"]
        opened[uri] = data
        # Invalidate old links even if analysis of this revision times out.
        checked[uri] = (version, None)
        index, errors = analyze(path, data)
        checked[uri] = (version, index)
        send(method="textDocument/publishDiagnostics",
             params=dict(uri=uri, diagnostics=errors, version=version))
        return
    data = opened[uri] if uri in opened else path.read_bytes().decode("utf8")
    if method == "textDocument/formatting":
        return format_document(path, data)
    if method.endswith("/documentSymbol"):
        return [dict(name=s["name"], kind=SYMBOL[s["kind"]], range=s["range"],
                     selectionRange=s["range"]) for s in symbols(data)]
    if method in ("textDocument/references", "textDocument/prepareRename",
                  "textDocument/rename", "textDocument/definition", "textDocument/hover"):
        version, index = checked.get(uri, (None, None))
        if uri not in checked:
            index, _ = analyze(path, data)
        selected = at_position(data, p["position"], index) if index else None
        if method not in ("textDocument/definition", "textDocument/hover"):
            return refactor(method, p, path, data, index, selected, version, versioned)
        if selected and selected.target in index:
            declaration = index[selected.target]
            if method == "textDocument/definition":
                return dict(uri=uri, range=next(ranges(data, [declaration])))
            if declaration.kind in ("binding", "parameter", "payload"):
                kind = {267: "bind", 268: "vary", 287: "const"}.get(declaration.lead, declaration.kind)
                return {"contents": {"language": "larprog", "value": kind + " " + declaration.name},
                        "range": next(ranges(data, [selected]))}
    elif method != "textDocument/completion":
        return None
    target, word, found = lookup(path, data, p["position"], opened)
    if method.endswith("/completion"):
        items = [dict(label=s["name"], kind=COMPLETION[s["kind"]], detail=s["signature"],
                      documentation=s["doc"]) for s in found]
        if target == path.as_uri():
            items += [dict(label=w, kind=14) for w in KEYWORDS]
        return items
    if index is not None and not selected and target == path.as_uri():
        # A field, comment or literal may spell the name of an unrelated local.
        return None
    for s in found:
        if s["name"] == word:
            if method.endswith("/definition"):
                return dict(uri=target, range=s["range"])
            if method.endswith("/hover"):
                return {"contents": [{"language": "larprog", "value": s["signature"]}, s["doc"]]}


def serve():
    opened = {}
    checked = {}
    versioned = False
    stopped = False
    while True:
        msg = read_message()
        if msg is None or msg.get("method") == "exit":
            return 0 if stopped else 1
        method = msg.get("method", "")
        try:
            if method == "shutdown":
                stopped = True
            params = msg.get("params", {})
            if method == "initialize":
                workspace = params.get("capabilities", {}).get("workspace", {})
                versioned = workspace.get("workspaceEdit", {}).get("documentChanges", False)
            result = handle(method, params, opened, checked, versioned)
            if "id" in msg:
                send(id=msg["id"], result=result)
        except (ValueError, KeyError, OSError, IndexError, sp.TimeoutExpired) as exc:
            if "id" in msg:
                send(id=msg["id"], error={"code": -32602, "message": str(exc)})
            else:
                print(str(exc), file=sys.stderr)


def main():
    mode = sys.argv[2]
    if mode == "lsp":
        return serve()
    if len(sys.argv) != 4:
        sys.exit(f"usage: larc {mode} FILE.larp")
    path = Path(sys.argv[3]).resolve()
    data = path.read_text(encoding="utf8")
    if mode == "doc":
        documents(path, data)
        return 0
    _, issues = analyze(path, data)
    for issue in issues:
        point = issue["range"]["start"]
        print(f'{path}:{point["line"]+1}:{point["character"]+1}: {issue.get("code", "error")} {issue["message"]}')
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
