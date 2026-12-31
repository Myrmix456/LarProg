"""Publish immutable release files, then conditionally publish their index."""
from hashlib import sha256
from pathlib import Path
from urllib.parse import urlsplit
import argparse
import http.client
import json
import os
import re
import subprocess
import sys
import tempfile
try:
    import tomllib
except ImportError:
    tomllib = None

# larc launches Python with -I. Import only from the installed tools directory.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from registry import version_key


def package(driver):
    # larc enforces the same language and dependency checks as a consumer.
    subprocess.run([driver, "check", "."], check=True)
    text = Path("Lar.toml").read_text(encoding="utf-8")
    if tomllib:
        spec = tomllib.loads(text)
    else:
        # larc has already checked its single-line quoted manifest dialect.
        spec = {}
        for line in text.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if line.startswith("["):
                section = spec.setdefault(line[1:-1], {})
            else:
                key, raw = line.split("=", 1)
                section[key.strip()] = json.loads(raw.strip())
    project = spec["package"]
    name, version = project["name"], project["version"]
    if project["kind"] != "lib":
        raise ValueError("only libraries can be published")
    if not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_-]{0,79}", name):
        raise ValueError("invalid package name")
    version_key(version)
    # A release must never override the consuming application's registry.
    manifest = f'[package]\nname = "{name}"\nversion = "{version}"\nkind = "lib"\n\n[dependencies]\n'
    for alias, value in sorted(spec.get("dependencies", {}).items()):
        if "/" in value or "\\" in value or not re.fullmatch(r"[a-zA-Z_][a-zA-Z0-9_]*", alias):
            raise ValueError("only registry dependencies can be published")
        # A plain local filename may contain letters. Check every version
        # operand rather than relying on an allowlist of label characters.
        requirement = value.partition("@")[2] if "@" in value else value
        if not requirement or (requirement[0] not in "*=<>^~" and "@" not in value and " " in requirement):
            raise ValueError("only registry dependencies can be published")
        for clause in requirement.split():
            if clause != "*":
                version_key(clause.lstrip("=<>^~"))
        manifest += f"{alias} = {json.dumps(value)}\n"
    source = Path("src/lib.larp")
    if source.is_symlink() or source.resolve().parent != Path.cwd() / "src":
        raise ValueError("source must be inside the package")
    data = source.read_bytes()
    if len(data) > 4 * 1024 * 1024 or len(manifest.encode()) > 16384:
        raise ValueError("package too large")
    return name, version, {"Lar.toml": manifest.encode(), "src/lib.larp": data}


def updated(raw, version, files):
    rows = {}
    for line in raw.decode("ascii").splitlines():
        if not re.fullmatch(r"[^ ]+ [0-9a-f]{64} [0-9a-f]{64}", line):
            raise ValueError("invalid registry index")
        key = line.split()[0]
        if key in rows:
            raise ValueError("invalid registry version")
        rows[key] = line
    if version in rows:
        raise ValueError("version already published")
    if len(rows) >= 256:
        raise ValueError("registry index full")
    rows[version] = version + " " + " ".join(sha256(data).hexdigest() for data in files.values())
    order = sorted(rows, key=version_key, reverse=True)
    data = "".join(rows[v] + "\n" for v in order).encode()
    if len(data) > 65536:
        raise ValueError("registry index too large")
    return data


def local(root, name, version, files):
    folder = Path(root).resolve() / name
    if folder.is_symlink():
        raise ValueError("invalid package directory")
    folder.mkdir(parents=True, exist_ok=True)
    lock = folder / ".publishing"
    lock.mkdir()
    try:
        index = folder / "index.txt"
        dst = folder / version
        raw = index.read_bytes() if index.exists() else b""
        new = updated(raw, version, files)
        if dst.exists() or dst.is_symlink():
            raise ValueError("release directory already exists")
        with tempfile.TemporaryDirectory(dir=folder) as temp:
            path = Path(temp)
            (path / "release/src").mkdir(parents=True)
            for key, data in files.items():
                (path / "release" / key).write_bytes(data)
            (path / "index.txt").write_bytes(new)
            (path / "release").rename(dst)
            (path / "index.txt").replace(index)
    finally:
        lock.rmdir()


def remote(root, name, version, files):
    url = urlsplit(root)
    if not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("expected a registry base URL")
    secure = url.scheme == "https"
    if not secure and not (url.scheme == "http" and url.hostname == "127.0.0.1" and url.port):
        raise ValueError("remote publication requires HTTPS")
    token = os.environ.get("LAR_REGISTRY_TOKEN") if secure else None

    def request(method, key, body=None, limit=65536, **headers):
        if token:
            headers["Authorization"] = "Bearer " + token
        conn = (http.client.HTTPSConnection if secure else http.client.HTTPConnection)(
            url.hostname, url.port, timeout=30)
        try:
            conn.request(method, f"{url.path.rstrip('/')}/{name}/{key}", body, headers)
            reply = conn.getresponse()
            data = reply.read(limit + 1)
            if len(data) > limit:
                raise ValueError("registry response too large")
            return reply.status, data, reply.getheader("ETag")
        finally:
            conn.close()

    code, raw, tag = request("GET", "index.txt")
    if code == 404:
        raw = b""
        condition = {"If-None-Match": "*"}
    elif code == 200 and tag and tag.startswith('"') and tag.endswith('"'):
        condition = {"If-Match": tag}
    else:
        raise ValueError(f"expected index with a strong ETag or 404, got {code}")
    new = updated(raw, version, files)
    for key, data in files.items():
        key = f"{version}/{key}"
        code, _, _ = request("PUT", key, data, **{"If-None-Match": "*"})
        if code == 412:
            # Retry a partial upload only when the bytes match exactly.
            status, previous, _ = request("GET", key, limit=4 * 1024 * 1024)
            if status == 200 and previous == data:
                continue
        if code not in (200, 201, 204):
            raise ValueError(f"upload failed for {key} ({code})")
    code, _, _ = request("PUT", "index.txt", new, **condition)
    if code not in (200, 201, 204):
        raise ValueError(f"index update rejected ({code}), retry after reviewing current releases")


def main():
    parser = argparse.ArgumentParser(prog="larc publish")
    parser.add_argument("driver")
    parser.add_argument("registry")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    try:
        name, version, files = package(args.driver)
        if args.dry_run:
            print(updated(b"", version, files).decode(), end="")
            return
        write = remote if "://" in args.registry else local
        write(args.registry, name, version, files)
        print(f"Published {name}@{version}")
    except (OSError, ValueError, KeyError, http.client.HTTPException, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
