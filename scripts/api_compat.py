"""Compare public LarProg declarations with a reviewed source baseline."""
import argparse
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "tests" / "compat" / "std.json"
TOKEN = re.compile(r'''//[^\n]*|"(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|\w+|::|->|<-|<<|>>|==|!=|<=|>=|\S''')


def declarations(source):
    """Keep ordered members and constant expressions, omit function bodies."""
    tokens = [m[0] for m in TOKEN.finditer(source) if not m[0].startswith("//")]
    result = {}
    i = 0
    while i < len(tokens):
        if tokens[i] != "pub":
            i += 1
            continue
        start = i
        kind, name = tokens[i + 1:i + 3]
        if kind not in {"task", "const", "record", "choice", "trait"}:
            raise ValueError(f"unrecognized public declaration {kind} {name}")
        if name in result:
            raise ValueError(f"duplicate public declaration {name}")
        i += 3
        if kind == "const":
            i = tokens.index(";", i) + 1
        else:
            i = tokens.index("{", i)
            if kind != "task":
                i = tokens.index("}", i) + 1
        result[name] = " ".join(tokens[start:i])
    return result


def snapshot(folder):
    return {f"{path.relative_to(folder).with_suffix('').as_posix()}::{name}": signature
            for path in sorted(folder.rglob("*.larp"))
            for name, signature in declarations(path.read_text(encoding="utf8")).items()}


def boundaries(source):
    """Track module bindings and foreign declarations independently of pub."""
    tokens = [m[0] for m in TOKEN.finditer(source) if not m[0].startswith("//")]
    entries = {}
    for i, token in enumerate(tokens):
        if token == "use":
            end = tokens.index(";", i)
            entries["use " + tokens[end - 1]] = " ".join(tokens[i:end])
        elif token in ("extern", "export"):
            end = tokens.index(";" if token == "extern" else "{", i)
            entries[token + " " + tokens[i + 3]] = " ".join(tokens[i:end])
    return entries


def boundary_snapshot(folder):
    return {f"{path.relative_to(folder).as_posix()}::{name}": signature
            for path in sorted(folder.rglob("*.larp"))
            for name, signature in boundaries(path.read_text(encoding="utf8")).items()}


def differences(before, after):
    for key, old in sorted(before.items()):
        if key not in after:
            yield f"removed {key}: {old}"
        elif old != after[key]:
            yield f"changed {key}\n- {old}\n+ {after[key]}"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--std", type=Path, default=ROOT / "std")
    parser.add_argument("--snapshot", action="store_true", help="print current declarations as JSON")
    parser.add_argument("--boundaries", action="store_true", help="check std imports and foreign signatures")
    args = parser.parse_args()
    if args.boundaries and args.baseline == BASELINE:
        args.baseline = BASELINE.with_name("boundaries.json")
    current = boundary_snapshot(args.std) if args.boundaries else snapshot(args.std)
    if not current:
        parser.error("no public declarations found")
    if args.snapshot:
        print(json.dumps(current, indent=2, sort_keys=True))
        return 0
    baseline = json.loads(args.baseline.read_text(encoding="utf8"))
    if not baseline:
        parser.error("empty baseline")
    errors = list(differences(baseline, current))
    for error in errors:
        print(error, file=sys.stderr)
    return int(bool(errors))


if __name__ == "__main__":
    sys.exit(main())
