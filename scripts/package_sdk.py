"""Build a native preview archive. Never create or publish a GitHub release."""
import argparse
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile
import zipfile

from install_sdk import digest, host, inventory
from provenance import identify

ROOT = Path(__file__).resolve().parents[1]


def build(driver, output, report):
    paths = driver.with_name("larc.paths").read_text(encoding="utf8").splitlines()
    identity = identify(driver)
    revision = identity["revision"]
    if not revision:
        raise ValueError("commit or isolate local changes before packaging a revision")
    kind, version = identity["backend"], identity["version"]
    output.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output) as temp:
        work = Path(temp)
        bundle = work / "bundle"
        payload = bundle / "payload"
        dest = payload / "bin"
        dest.mkdir(parents=True)
        pair = work / "pair"
        sp.run([driver, "selfhost", pair, "--emit-ir"], cwd=work, check=True, timeout=300)
        artifacts = {name + ext: digest(pair / (name + ext))
                     for name in ("larc", "larc-check") for ext in (driver.suffix, ".ll")}
        if report:
            data = json.loads(report.read_text(encoding="utf8"))
            plan = Path(paths[7]).parent / "tests.txt"
            tests = [block.splitlines()[0] for block in plan.read_text(encoding="utf8").strip().split("\n\n")]
            if data.get("provenance") != identity:
                raise ValueError("Stage 4 provenance does not match this build")
            if (data["platform"] != sys.platform or set(tests) != set(data["tests"])
                    or len(tests) != len(data["tests"])
                    or data["independent_builds"] != 2 or data["artifacts"] != artifacts
                    or data["generations"] != ["stage3", "stage4"] or not data["tests"]
                    or any(row["exit"] != 0 for row in data["tests"].values())):
                raise ValueError("Stage 4 report does not match these binaries")
            shutil.copyfile(report, bundle / "stage4.json")
        for name in ("larc", "larc-check"):
            shutil.copy2(pair / (name + driver.suffix), dest)
        support = payload / "support"
        support.mkdir()
        for key, expected in identity["objects"].items():
            shutil.copyfile(Path(paths[7]) / Path(key).name, payload / key)
            if digest(payload / key) != expected:
                raise ValueError("runtime object changed during packaging: " + key)
        for folder in ("std", "runtime", "bootstrap", "compiler/include", "scripts"):
            for path in (ROOT / folder).rglob("*"):
                if path.suffix in {".c", ".h", ".larp", ".md", ".py"}:
                    copy = payload / path.relative_to(ROOT)
                    copy.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(path, copy)
        shutil.copyfile(ROOT / "LICENSE", payload / "LICENSE")
        shutil.copyfile(ROOT / "scripts/install_sdk.py", bundle / "install.py")
        shutil.copyfile(ROOT / "tests/sdk.py", bundle / "verify_sdk.py")
        shutil.copyfile(ROOT / "docs/install.md", bundle / "README.md")
        metadata = dict(platform=host(), backend=kind, version=version, revision=revision,
                        stage4=bool(report), compiler=identity["compiler"], files=inventory(payload),
                        installer_sha256=digest(bundle / "install.py"),
                        report_sha256=digest(bundle / "stage4.json") if report else None)
        if identify(driver) != identity:
            raise ValueError("build changed while packaging")
        if report and json.loads((bundle / "stage4.json").read_bytes()) != data:
            raise ValueError("Stage 4 report changed while packaging")
        (bundle / "manifest.json").write_bytes(json.dumps(metadata, indent=2, sort_keys=True).encode())
        name = f"larprog-preview-{revision[:12]}-{host()}.zip"
        with zipfile.ZipFile(work / name, "w") as archive:
            for path in sorted(bundle.rglob("*")):
                if path.is_file():
                    info = zipfile.ZipInfo(path.relative_to(bundle).as_posix())
                    archive.writestr(info, path.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        (work / name).replace(output / name)
        (output / (name + ".sha256")).write_bytes(f"{digest(output/name)}  {name}\n".encode())
        print(output / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--stage4", type=Path)
    options = parser.parse_args()
    build(options.driver.resolve(), options.output.resolve(), options.stage4)
