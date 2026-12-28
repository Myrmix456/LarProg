"""Compare consecutive self-builds and replay the CMake test plan on each."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import subprocess as sp
import sys
import tempfile


def digest(data):
    return sha256(data).hexdigest()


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


def verify(installed, manifest, work):
    plan = [block.splitlines() for block in manifest.read_text(encoding="utf8").strip().split("\n\n")]
    names = [entry[0] for entry in plan]
    if len(set(names)) != len(plan) or not {"bootstrap/selfhost", "integration/run"} <= set(names):
        raise ValueError("invalid Stage 4 test plan")
    previous = installed
    artifacts = {}
    baseline = {}
    for generation in ("stage3", "stage4"):
        dest = work / generation
        sp.run([previous, "selfhost", dest, "--emit-ir"], cwd=work, check=True, timeout=300)
        driver = dest / installed.name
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
        "artifacts": {name: digest(data) for name, data in artifacts.items()},
        "tests": {name: {"exit": code, "stdout": digest(out), "stderr": digest(err)}
                  for name, (code, out, err) in baseline.items()},
    }


if __name__ == "__main__":
    installed, manifest = (Path(arg).resolve() for arg in sys.argv[1:])
    report = manifest.with_name("stage4.json")
    report.unlink(missing_ok=True)
    with tempfile.TemporaryDirectory(dir=".") as scratch:
        result = verify(installed, manifest, Path(scratch).resolve())
    report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf8")
    print(f"Identical artifacts and {len(result['tests'])} matching test results. SHA-256 report: {report}")
