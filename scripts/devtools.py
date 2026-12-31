"""LarProg documents, static analysis and an LSP 3.x server over stdio."""
import json
import os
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
KEYWORDS = "task pub bind vary give show when else cycle break continue defer match choice record trait unsafe use const".split()
# String literals (including the C ABI marker) are blanked before matching.
DECL = re.compile(r'\b(?:(pub|export)\s+)?(task|record|choice|trait|const|bind|vary)\s+([A-Za-z_]\w*)')
# Comments and literals end at the line boundary even while typing. Track
# whether a quote closed so a cursor just after it is back in code.
HIDE = re.compile(r"""//[^\r\n]*|(?P<quote>["'])(?:\\[^\r\n]?|(?!(?P=quote))[^\\\r\n])*(?P<closed>(?P=quote))?""")
IMPORT = re.compile(r"\buse\s+(\w+(?:\s*\.\s*\w+)*)(?:\s+as\s+(\w+))?\s*;", re.ASCII)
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


def link_rows(rows):
    if len(rows) % 6:
        raise ValueError("unexpected larc-check reference format")
    for i in range(0, len(rows), 6):
        node, target, offset, name, kind, lead = rows[i:i+6]
        yield Link(int(node), int(target), int(offset), name, kind, int(lead))


def validate(item, source):
    if not item.name or item.offset < 0 or not source.startswith(item.name.encode("ascii"), item.offset):
        raise ValueError("source and compiler positions disagree")
    return item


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
        rows = result.stdout.decode("utf8").splitlines()
        if not rows or rows[0] != "LPREF1":
            raise ValueError("unexpected larc-check reference format")
        raw = text.encode("utf8")
        index = {s.node: validate(s, raw) for s in link_rows(rows[1:])}
        return index, list(warnings(text, index))
    return None, [diagnostic(result, source, text)]


def diagnostic(result, source, text, paths=None):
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
    elif match and paths and Path(match[1]) in paths:
        diag["message"] = str(paths[Path(match[1])]) + message[len(match[1]):]
    return diag


def at_position(text, position, index):
    lines = text.split("\n")
    row, col = position["line"], position["character"]
    if row < 0 or col < 0 or row >= len(lines) or col > units(lines[row]):
        return None
    left = lines[row].encode("utf-16-le")[:2 * col].decode("utf-16-le")
    offset = sum(len(line.encode("utf8")) + 1 for line in lines[:row]) + len(left.encode("utf8"))
    return next((s for s in index.values() if s.offset <= offset <= s.offset + len(s.name)), None)


def imports(text):
    for match in IMPORT.finditer(mask(text)):
        parts = re.split(r"\s*\.\s*", match[1])
        std = parts[0] == "std" and len(parts) > 1
        yield match[2] or parts[-1], std, Path(*(parts[1:] if std else parts)).with_suffix(".larp")


class Graph:
    """IDs belong to one compiler invocation. File and byte position survive a new entry."""
    def __init__(self, output, paths, sources):
        rows = output.decode("utf8").splitlines()
        if not rows or rows[0] != "LPREF2":
            raise ValueError("unexpected larc-check project reference format")
        stop = 2 + int(rows[1]) * 3
        units = [(int(rows[i]), int(rows[i + 1]), paths[Path(rows[i + 2])])
                 for i in range(2, stop, 3)]
        self.files = {path: {} for _, _, path in units}
        self.declarations = {}
        current = 0
        raw = sources[units[0][2]].encode("utf8")
        for item in link_rows(rows[stop:]):
            while item.node > units[current][0]:
                current += 1
                raw = sources[units[current][2]].encode("utf8")
            _, base, path = units[current]
            local = validate(item._replace(offset=item.offset - base), raw)
            self.files[path][item.node] = local
            if item.node == item.target:
                self.declarations[item.node] = (path, local)

    def sites(self, owner, decl, include=True):
        # Node IDs are local to one graph. Anchor at the declaration's
        # physical file, byte position and spelling across entry points.
        targets = {s.node for s in self.files.get(owner, {}).values()
                   if s.node == s.target and (s.offset, s.name, s.kind) ==
                   (decl.offset, decl.name, decl.kind)}
        for path, index in self.files.items():
            for site in index.values():
                if site.target in targets and (include or site.node != site.target):
                    yield path, site


class Project:
    """One consistent source snapshot per request, including every open buffer."""
    def __init__(self, opened, roots):
        self.uris = {file_path(uri): uri for uri in opened}
        self.sources = {path: opened[uri] for path, uri in self.uris.items()}
        self.roots = roots
        self.edges = {}
        self.graphs = {}
        self.inputs = {}

    def read(self, path):
        if path not in self.sources:
            self.sources[path] = path.read_bytes().decode("utf8")
        return self.sources[path]

    def dependencies(self, path):
        if path not in self.edges:
            self.edges[path] = list(imports(self.read(path)))
        return self.edges[path]

    def check(self, entry):
        if entry in self.graphs:
            return self.graphs[entry]
        # The compiler resolves every dotted import relative to the entry,
        # including those inside subdirectories. Keep std in its own tree.
        with tempfile.TemporaryDirectory() as work:
            base, lib = Path(work) / "src", Path(work) / "std"
            source = base / entry.name
            paths = {}
            todo = [(source, entry)]
            while todo:
                dest, path = todo.pop()
                if dest in paths:
                    continue
                paths[dest] = path
                try:
                    data = self.read(path)
                except (OSError, UnicodeError):
                    if path == entry:
                        raise
                    continue  # Let the checker diagnose the missing import.
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data.encode("utf8"))
                for _, std, relative in self.dependencies(path):
                    dep = ((LIB if std else entry.parent) / relative).resolve()
                    todo.append(((lib if std else base) / relative, dep))
            args = [CHECKER, source, "--std", lib, "--project-references"]
            if not re.search(r"\btask\s+main\s*\(", mask(self.sources[entry])):
                args.append("--lib")
            result = sp.run(args, cwd=work, stdin=sp.DEVNULL, capture_output=True, timeout=30)
            self.inputs[entry] = set(paths.values())
            if result.returncode:
                value = None, [diagnostic(result, source, self.sources[entry], paths)]
            else:
                graph = Graph(result.stdout, paths, self.sources)
                value = graph, list(warnings(self.sources[entry], graph.files[entry]))
            self.graphs[entry] = value
            return value

    def entries(self):
        candidates = set(self.uris)
        for root in self.roots:
            for folder, dirs, names in os.walk(root):
                dirs[:] = [d for d in dirs if d not in (".git", ".lar-cache", "node_modules", "build")
                           and not d.startswith(".larc-") and not (Path(folder) / d).is_symlink()]
                for name in names:
                    path = Path(folder) / name
                    if path.suffix in (".larp", ".lar") and not path.is_symlink() and path.is_file():
                        candidates.add(path.resolve())
        return sorted(candidates)

    def reachable(self, entry):
        """Walk potential imports only to select checker inputs, never to infer a link."""
        todo, seen = [entry], set()
        while todo:
            path = todo.pop()
            if path in seen:
                continue
            seen.add(path)
            try:
                deps = [((LIB if std else entry.parent) / rel).resolve()
                        for _, std, rel in self.dependencies(path)]
            except (OSError, UnicodeError):
                continue
            yield path, deps
            todo.extend(deps)

    def context(self, path):
        graph, errors = self.check(path)
        if graph:
            return graph, errors
        # A submodule can import siblings relative to the application entry
        # and fail as an isolated library. Prefer an open, checked application.
        for entry in self.uris:
            if entry.parent == path.parent or entry.parent not in path.parents:
                continue
            if any(path in deps for _, deps in self.reachable(entry)):
                parent, _ = self.check(entry)
                self.inputs[path].update(self.inputs[entry])
                if parent and path in parent.files:
                    return parent, list(warnings(self.sources[path], parent.files[path]))
        return None, errors

    def references(self, graph, item, include):
        if item is None or item.target not in graph.declarations:
            return []
        owner, decl = graph.declarations[item.target]
        sites = {}

        def collect(current):
            for path, site in current.sites(owner, decl, include):
                sites.setdefault(path, {})[site.offset] = site

        collect(graph)
        if decl.lead == 286:  # Only pub declarations are visible to other modules.
            covered = set()
            for entry in self.entries():
                try:
                    if not any(owner in deps and (entry.parent, path) not in covered
                               and decl.name in self.sources[path]
                               for path, deps in self.reachable(entry)):
                        continue
                    other, _ = self.check(entry)
                    if other:
                        collect(other)
                        covered.update((entry.parent, path) for path in other.files)
                except (OSError, UnicodeError):
                    continue  # Concurrently removed or unreadable source.
        return [dict(uri=self.uris.get(path, path.as_uri()), range=r)
                for path in sorted(sites) for r in ranges(self.sources[path], sites[path].values())]

    def rename_graphs(self, owner, decl, selected):
        """Check importers before editing, including alternate entry roots."""
        graphs = {entry: graph for entry, (graph, _) in self.graphs.items() if graph is selected}
        candidates = {}
        mentions = {}
        identifier = re.compile(rf"\b{re.escape(decl.name)}\b", re.ASCII)
        for entry in self.entries():
            imports_owner = False
            reachable = set()
            for path, deps in self.reachable(entry):
                reachable.add(path)
                if owner in deps:
                    if path not in mentions:
                        mentions[path] = bool(identifier.search(mask(self.sources[path])))
                    imports_owner |= mentions[path]
            candidates[entry] = reachable
            if imports_owner and entry not in graphs:
                graph, errors = self.check(entry)
                if graph is None:
                    raise ValueError(f"cannot check importer {entry}: {errors[0]['message']}")
                graphs[entry] = graph
        # A submodule can resolve the same import to different files when
        # compiled independently. Check every valid context using that file.
        changed = {path for graph in graphs.values() for path, _ in graph.sites(owner, decl)}
        for entry, reachable in candidates.items():
            if entry not in graphs and changed.intersection(reachable):
                graph, _ = self.check(entry)
                if graph is not None:
                    graphs[entry] = graph
        return graphs


def editable(path, roots):
    return any(root in path.parents for root in roots) and LIB.resolve() not in path.parents


def refactor(method, params, path, project, graph, item, checked, versioned):
    text = project.sources[path]
    declaration = graph.declarations.get(item.target) if item else None
    local = item and item.kind in ("binding", "parameter", "payload")
    public = (declaration and item.lead == 286 and item.name != "main" and item.kind in
              ("task", "record", "choice", "constant", "trait") and
              editable(declaration[0], project.roots) and editable(path, project.roots))
    if method == "textDocument/prepareRename":
        return next(ranges(text, [item])) if local or public else None
    if not declaration or not (local or public):
        raise ValueError("select a checked local or a public declaration in the workspace")
    name = params["newName"]
    if not isinstance(name, str) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", name) or name == "_":
        raise ValueError("invalid LarProg identifier")
    if public and name == "main":
        raise ValueError("rename cannot create an application entry point")
    owner, decl = declaration
    if public:
        graphs = project.rename_graphs(owner, decl, graph)
    else:
        graphs = {entry: g for entry, (g, _) in project.graphs.items() if g is graph}
    sites = {}
    for current in graphs.values():
        for file, site in current.sites(owner, decl):
            if public and not editable(file, project.roots):
                raise ValueError(f"rename would modify a file outside the workspace: {file}")
            sites.setdefault(file, {})[site.offset] = site

    updated = Project({}, project.roots)
    updated.sources.update(project.sources)
    edits = {}
    for file, positions in sorted(sites.items()):
        raw = project.sources[file].encode("utf8")
        ordered = sorted(positions.values(), key=lambda s: s.offset)
        parts = []
        start = 0
        for site in ordered:
            parts.extend((raw[start:site.offset], name.encode("ascii")))
            start = site.offset + len(site.name)
        updated.sources[file] = b"".join([*parts, raw[start:]]).decode("utf8")
        uri = project.uris.get(file, file.as_uri())
        edits[uri] = [dict(range=r, newText=name) for r in ranges(project.sources[file], ordered)]

    # Compile each edited overlay from the same entry. Identifier-only
    # changes preserve node IDs; compare every target, including untouched uses.
    for entry, before in graphs.items():
        expected = {(file, site.offset) for file, site in before.sites(owner, decl)}
        for file in before.files.keys() & sites.keys():
            if any((file, offset) not in expected for offset in sites[file]):
                raise ValueError(f"ambiguous reference across import roots: {file}")
        after, issues = updated.check(entry)
        if after is None:
            raise ValueError(issues[0]["message"])
        if before.files.keys() != after.files.keys():
            raise ValueError("rename changes the import graph")
        for file, index in before.files.items():
            actual = after.files[file]
            if index.keys() != actual.keys():
                raise ValueError("rename changes the set of references")
            for node, old in index.items():
                spelling = name if (file, old.offset) in expected else old.name
                if actual[node] != old._replace(offset=actual[node].offset, name=spelling):
                    raise ValueError("rename changes the meaning of another reference")
    for file in set().union(*(g.files for g in graphs.values())):
        if file not in project.uris and file.read_bytes() != project.sources[file].encode("utf8"):
            raise ValueError(f"file changed during rename: {file}")
    if versioned:
        return {"documentChanges": [dict(textDocument=dict(uri=uri, version=checked.get(uri, (None,))[0]),
                                         edits=changes) for uri, changes in edits.items()]}
    return {"changes": edits}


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


def lookup(path, data, position, project):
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
        for name, std, relative in project.dependencies(path):
            if alias == name:
                dep = ((LIB if std else path.parent) / relative).resolve()
                uri = project.uris.get(dep, dep.as_uri())
                contents = project.read(dep)
                return uri, word, [s for s in symbols(contents) if s["public"]]
        return path.as_uri(), word, []
    return path.as_uri(), word, list(symbols(data))


def handle(method, p, opened, checked, versioned, roots):
    if method == "initialize":
        folders = [f["uri"] for f in p.get("workspaceFolders") or []]
        for uri in folders or [p.get("rootUri")]:
            if uri and urlsplit(uri).scheme == "file":
                roots.add(file_path(uri))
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
    elif method.endswith(("/didOpen", "/didChange")):
        version = doc.get("version")
        previous, _ = checked.get(uri, (None, None))
        if (method.endswith("/didChange") and previous is not None
                and version is not None and version <= previous):
            return
        data = doc["text"] if "text" in doc else p["contentChanges"][-1]["text"]
        opened[uri] = data
        checked[uri] = (version, set())
    project = Project(opened, roots)
    if method.endswith(("/didOpen", "/didChange", "/didClose")):
        for document, (version, deps) in checked.items():
            if document != uri and path not in deps:
                continue
            entry = file_path(document)
            graph, errors = project.context(entry)
            checked[document] = (version, project.inputs[entry])
            send(method="textDocument/publishDiagnostics",
                 params=dict(uri=document, diagnostics=errors, version=version))
        return
    data = project.read(path)
    if method == "textDocument/formatting":
        return format_document(path, data)
    if method.endswith("/documentSymbol"):
        return [dict(name=s["name"], kind=SYMBOL[s["kind"]], range=s["range"],
                     selectionRange=s["range"]) for s in symbols(data)]
    if method in ("textDocument/references", "textDocument/prepareRename",
                  "textDocument/rename", "textDocument/definition", "textDocument/hover"):
        graph, _ = project.context(path)
        index = graph.files[path] if graph else None
        selected = at_position(data, p["position"], index) if index else None
        if method == "textDocument/references":
            return project.references(graph, selected, p["context"]["includeDeclaration"])
        if method not in ("textDocument/definition", "textDocument/hover"):
            return refactor(method, p, path, project, graph, selected, checked, versioned)
        if selected and selected.target in graph.declarations:
            owner, declaration = graph.declarations[selected.target]
            if method == "textDocument/definition":
                return dict(uri=project.uris.get(owner, owner.as_uri()),
                            range=next(ranges(project.sources[owner], [declaration])))
            if declaration.kind in ("binding", "parameter", "payload"):
                kind = {267: "bind", 268: "vary", 287: "const"}.get(declaration.lead, declaration.kind)
                return {"contents": {"language": "larprog", "value": kind + " " + declaration.name},
                        "range": next(ranges(data, [selected]))}
    elif method != "textDocument/completion":
        return None
    target, word, found = lookup(path, data, p["position"], project)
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
    roots = set()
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
            result = handle(method, params, opened, checked, versioned, roots)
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
