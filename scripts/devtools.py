"""LarProg documents, static analysis and an LSP 3.x server over stdio."""
import json
from pathlib import Path
import re
import subprocess as sp
import sys
import tempfile
from urllib.parse import urlsplit
from urllib.request import url2pathname

DRIVER = Path(sys.argv[1])
LIB = Path(__file__).resolve().parents[1] / "std"
KEYWORDS = "task pub bind vary give show when else cycle break continue match choice record trait unsafe use const".split()
# String literals (including the C ABI marker) are blanked before matching.
DECL = re.compile(r'\b(?:(pub|export)\s+)?(task|record|choice|trait|const|bind|vary)\s+([A-Za-z_]\w*)')
HIDE = re.compile(r"""//[^\n]*|"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'""")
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


def warnings(text):
    hidden = mask(text)
    for symbol in symbols(text):
        if symbol["kind"] not in ("bind", "vary") or symbol["name"].startswith("_"):
            continue
        name = symbol["name"]
        if not re.search(r"\b" + name + r"\b", hidden[symbol["offset"] + len(name):]):
            yield {"range": symbol["range"], "severity": 2, "code": "W001",
                   "message": f"Unused binding {name}", "source": "larc"}


def diagnostics(path, text):
    # The temporary sibling keeps relative imports intact without writing
    # changes into the editor's file. Only check, never execute a workspace.
    with tempfile.TemporaryDirectory() as work:
        copy = tempfile.NamedTemporaryFile(dir=path.parent, suffix=".larp", delete=False)
        source = Path(copy.name)
        try:
            with copy:
                copy.write(text.encode("utf8"))
            flags = [] if re.search(r"\btask\s+main\s*\(", mask(text)) else ["--lib"]
            result = sp.run([DRIVER, "check", source, *flags], cwd=work,
                            capture_output=True, timeout=30)
        finally:
            source.unlink(missing_ok=True)
    if not result.returncode:
        return list(warnings(text))
    error = result.stderr.decode("utf8", "replace").splitlines()
    message = error[0] if error else "Compiler check failed"
    diag = {"range": span(0, 0, 1), "severity": 1, "message": message, "source": "larc"}
    match = DIAG.match(message)
    if match and Path(match[1]) == source:
        row = int(match[2]) - 1
        line = text.split("\n")[row]
        start = units(line.encode("utf8")[:int(match[3])-1].decode("utf8", "replace"))
        diag.update(range=span(row, start, 1), code=match[4], message=match[5])
    return [diag]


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


def handle(method, p, opened):
    if method == "initialize":
        return {"capabilities": {"textDocumentSync": 1, "hoverProvider": True,
                "documentSymbolProvider": True, "definitionProvider": True,
                "completionProvider": {"triggerCharacters": [":"]}}}
    if not method.startswith("textDocument/"):
        return None
    doc = p["textDocument"]
    uri = doc["uri"]
    path = file_path(uri)
    if method.endswith("/didClose"):
        opened.pop(uri, None)
        send(method="textDocument/publishDiagnostics", params=dict(uri=uri, diagnostics=[]))
        return
    if method.endswith(("/didOpen", "/didChange")):
        data = doc["text"] if "text" in doc else p["contentChanges"][-1]["text"]
        opened[uri] = data
        errors = diagnostics(path, data)
        send(method="textDocument/publishDiagnostics",
             params=dict(uri=uri, diagnostics=errors, version=doc.get("version")))
        return
    data = opened[uri] if uri in opened else path.read_text(encoding="utf8")
    if method.endswith("/documentSymbol"):
        return [dict(name=s["name"], kind=SYMBOL[s["kind"]], range=s["range"],
                     selectionRange=s["range"]) for s in symbols(data)]
    target, word, found = lookup(path, data, p["position"], opened)
    if method.endswith("/completion"):
        items = [dict(label=s["name"], kind=COMPLETION[s["kind"]], detail=s["signature"],
                      documentation=s["doc"]) for s in found]
        if target == path.as_uri():
            items += [dict(label=w, kind=14) for w in KEYWORDS]
        return items
    for s in found:
        if s["name"] == word:
            if method.endswith("/definition"):
                return dict(uri=target, range=s["range"])
            if method.endswith("/hover"):
                return {"contents": [{"language": "larprog", "value": s["signature"]}, s["doc"]]}


def serve():
    opened = {}
    stopped = False
    while True:
        msg = read_message()
        if msg is None or msg.get("method") == "exit":
            return 0 if stopped else 1
        method = msg.get("method", "")
        try:
            if method == "shutdown":
                stopped = True
            result = handle(method, msg.get("params", {}), opened)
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
    issues = diagnostics(path, data)
    for issue in issues:
        point = issue["range"]["start"]
        print(f'{path}:{point["line"]+1}:{point["character"]+1}: {issue.get("code", "error")} {issue["message"]}')
    return 1 if issues else 0


if __name__ == "__main__":
    sys.exit(main())
