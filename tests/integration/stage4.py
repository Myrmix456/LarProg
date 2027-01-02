"""Compare consecutive self-builds and replay the CMake test plan on each."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess as sp
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from provenance import identify, object_inventory


def digest(data):
    return sha256(data).hexdigest()


# Record optional paths alongside stream hashes. A successful fallback
# must remain distinguishable from execution on the intended device.
OPTIONAL = {
    "integration/web_client": {"tls-self-signed", "ipv6-loopback"},
    "integration/gpu": {"opencl-c", "opencl-larprog"},
    "integration/gui": {"window"},
    "integration/targets": {"wasm-link", "wasm-runtime"},
    "integration/freestanding": {"riscv-link", "riscv-runtime", "cross-images"},
}


def coverage(baseline):
    checks = {}
    for suite, expected in OPTIONAL.items():
        seen = {}
        for line in baseline[suite][1].splitlines():
            if line.startswith(b"LP-COVERAGE "):
                _, name, status = line.decode("ascii").split()
                if name in seen or name not in expected:
                    raise ValueError(f"{suite}: unexpected coverage entry {name}")
                seen[name] = status
        if seen.keys() != expected:
            raise ValueError(f"{suite}: missing coverage entries {sorted(expected - seen.keys())}")
        checks[suite] = seen
    return checks


def replay(item, driver, installed, work):
    name, *command = item
    # Stage 0 unit tests use the same reference programs in both runs.
    if name not in ("front", "runtime") and command.count(installed.as_posix()) != 1:
        raise ValueError(f"{name}: expected one driver argument")
    command = [str(driver) if arg == installed.as_posix() else arg for arg in command]
    p = sp.run(command, cwd=work, capture_output=True, timeout=600)
    if p.returncode:
        raise RuntimeError(f"{driver}: {name} failed ({p.returncode})\n"
                           f"{p.stdout[-2000:]!r}\n{p.stderr[-3000:]!r}")
    return name, (p.returncode, p.stdout, p.stderr)


def independent_tree(installed, manifest, folder, cmake, config, options):
    """Build a fresh seed and runtime from a separate copy of the input files."""
    root = Path(__file__).resolve().parents[2]
    source = folder / "second source"
    build = folder / "second build"
    (source / "compiler").mkdir(parents=True)
    for name in ("CMakeLists.txt", "compiler/CMakeLists.txt"):
        shutil.copy2(root / name, source / name)
    for name in ("apps", "benchmarks", "bootstrap", "compiler/src", "compiler/include",
                 "docs/samples", "examples", "runtime", "scripts", "std", "tests"):
        shutil.copytree(root / name, source / name, ignore=shutil.ignore_patterns("__pycache__"))
    sp.run([cmake, "-S", source, "-B", build, *options], check=True, timeout=300)
    command = [cmake, "--build", build, "--parallel", "3"]
    if config:
        command.extend(["--config", config])
    sp.run(command, check=True, timeout=600)
    second_plan = build / "compiler" / "stages" / config / manifest.name
    second_driver = build / "compiler"
    if installed.parent.name == config:
        second_driver /= config
    return second_driver / installed.name, second_plan, source, build


def verify(installed, manifest, work, artifacts, baseline):
    plan = [block.splitlines() for block in manifest.read_text(encoding="utf8").strip().split("\n\n")]
    names = [entry[0] for entry in plan]
    if len(set(names)) != len(plan) or not {"bootstrap/selfhost", "integration/run"} <= set(names):
        raise ValueError("invalid Stage 4 test plan")
    previous = installed
    if baseline and set(names) != set(baseline):
        raise AssertionError("different test plans across build directories")
    config = (installed.parent / "larc.paths").read_bytes()
    for generation in ("stage3", "stage4"):
        dest = work / generation
        sp.run([previous, "selfhost", dest, "--emit-ir"], cwd=work, check=True, timeout=300)
        driver = dest / installed.name
        if (dest / "larc.paths").read_bytes() != config:
            raise AssertionError("selfhost did not preserve its local configuration")
        for program in ("larc", "larc-check"):
            for suffix in (installed.suffix, ".ll"):
                name = program + suffix
                data = (dest / name).read_bytes()
                if not data or artifacts.setdefault(name, data) != data:
                    raise AssertionError(f"{generation}: changed or empty artifact {name} "
                                         f"{digest(artifacts.get(name, b''))} vs {digest(data)}")
                print(generation, name, digest(data), flush=True)

        # Each suite creates its own scratch space. Do not compare elapsed time,
        # temporary paths in CTest progress lines or process scheduling order.
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [pool.submit(replay, item, driver, installed, work) for item in plan]
            for job in jobs:
                name, result = job.result()
                expected = baseline.setdefault(name, result)
                for field, a, b in zip(("exit", "stdout", "stderr"), expected, result):
                    if a != b:
                        raise AssertionError(f"{generation}: {name} {field} differs: "
                                             f"{str(a)[:500]} vs {str(b)[:500]}")
                print(generation, name, "passed", flush=True)
        previous = driver
    return {
        "generations": ["stage3", "stage4"],
        "optional_checks": coverage(baseline),
        "artifacts": {name: digest(data) for name, data in artifacts.items()},
        "tests": {name: {"exit": code, "stdout": digest(out), "stderr": digest(err)}
                  for name, (code, out, err) in baseline.items()},
    }


if __name__ == "__main__":
    installed, manifest = (Path(arg).resolve() for arg in sys.argv[1:3])
    cmake, config, *options = sys.argv[3:]
    report = manifest.with_name("stage4.json")
    report.unlink(missing_ok=True)
    identity = identify(installed)
    artifacts = {}
    baseline = {}
    with tempfile.TemporaryDirectory(dir=".") as scratch, tempfile.TemporaryDirectory() as other:
        work = Path(scratch).resolve()
        folder = Path(other).resolve()
        second, second_plan, source, build = independent_tree(
            installed, manifest, folder, cmake, config, options)
        paths = (second.parent / "larc.paths").read_text(encoding="utf8").splitlines()
        if Path(paths[1]).resolve() != source or Path(paths[5]).resolve() != build:
            raise AssertionError("second build still references the original tree")
        if not Path(paths[7]).resolve().is_relative_to(build):
            raise AssertionError("second build reused original support objects")
        rebuilt = object_inventory(Path(paths[7]), identity["compiler"])
        if rebuilt != identity["objects"]:
            names = sorted(k for k in rebuilt.keys() | identity["objects"].keys()
                           if rebuilt.get(k) != identity["objects"].get(k))
            raise AssertionError(f"runtime objects differ across independent builds: {names}")
        print("Checking original tree", flush=True)
        result = verify(installed, manifest, work, artifacts, baseline)
        print("Checking independent tree", flush=True)
        verify(second, second_plan, folder, artifacts, baseline)
        result["independent_builds"] = 2
        result["platform"] = sys.platform
    if identify(installed) != identity:
        raise RuntimeError("Stage 4 inputs changed during verification")
    result["provenance"] = identity
    for suite, checks in result["optional_checks"].items():
        for name, status in checks.items():
            print(f"{suite} {name}: {status}")
    report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf8")
    print(f"Identical artifacts and {len(result['tests'])} matching test results in two trees. "
          f"SHA-256 report: {report}")
