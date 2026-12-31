"""Build a static LarProg registry from NAME/VERSION/{Lar.toml,src/lib.larp}."""
import argparse
import hashlib
from pathlib import Path
import re
import tempfile


def version_key(version):
    """Same ordering as bootstrap/versions.larp, shared with the publisher."""
    core, dash, pre = version.partition("-")
    if len(version) > 255 or not re.fullmatch(
            r"(?:0|[1-9][0-9]{0,9})(?:\.(?:0|[1-9][0-9]{0,9})){2}", core):
        raise ValueError(f"invalid version: {version}")
    parts = tuple(map(int, core.split(".")))
    if max(parts) > 2147483647:
        raise ValueError(f"version component overflow: {version}")
    labels = []
    if dash:
        for label in pre.split("."):
            if not re.fullmatch(r"[a-zA-Z0-9-]+", label):
                raise ValueError(f"invalid prerelease identifier: {version}")
            if label.isdigit():
                if label.startswith("0") and len(label) > 1:
                    raise ValueError(f"invalid numeric identifier: {version}")
                labels.append((0, int(label)))
            else:
                labels.append((1, label))
    return parts, not dash, tuple(labels)


def artifact(path, limit):
    data = path.read_bytes()
    if len(data) > limit or b"\0" in data:
        raise ValueError(f"{path}: oversized artifact or embedded NUL")
    data.decode("utf8")
    return hashlib.sha256(data).hexdigest()


def index(folder):
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]{0,79}", folder.name):
        raise ValueError(f"{folder}: invalid package name")
    releases = []
    for path in folder.iterdir():
        if not path.is_dir() or path.name.startswith("."):
            continue
        version = version_key(path.name)
        manifest = artifact(path / "Lar.toml", 16384)
        source = artifact(path / "src/lib.larp", 4 * 1024 * 1024)
        releases.append((version, f"{path.name} {manifest} {source}\n"))
    if not 1 <= len(releases) <= 256:
        raise ValueError(f"{folder}: expected 1 to 256 releases")
    data = "".join(row for _, row in sorted(releases, reverse=True)).encode()
    if len(data) > 65536:
        raise ValueError(f"{folder}: registry index too large")
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("--check", action="store_true", help="compare indexes without writing")
    args = parser.parse_args()
    try:
        indexes = {p / "index.txt": index(p) for p in sorted(args.root.iterdir())
                   if p.is_dir() and not p.name.startswith(".")}
        if not indexes:
            parser.error("no packages found")
        for path, data in indexes.items():
            if args.check:
                if not path.is_file() or path.read_bytes() != data:
                    parser.error(f"{path}: stale index")
            else:
                with tempfile.TemporaryDirectory(dir=path.parent) as temp:
                    staged = Path(temp) / "index.txt"
                    staged.write_bytes(data)
                    staged.replace(path)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
