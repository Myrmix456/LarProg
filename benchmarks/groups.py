"""Run the task-group stress workload in one long-lived process."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import subprocess as sp
import tempfile

from measure import measure


def run(driver, groups, timeout):
    source = Path(__file__).with_suffix(".larp")
    with tempfile.TemporaryDirectory() as temp:
        folder = Path(temp)
        exe = folder / ("groups" + driver.suffix)
        sp.run([driver, "build", source, "-O3"], cwd=folder, check=True, timeout=120)
        output, errors, stats = measure([exe], f"{groups}\n".encode(), folder, timeout)
        jobs = groups * 64
        if errors or output.splitlines() != [str(jobs).encode()]:
            raise RuntimeError((output, errors))
        return dict(groups=groups, jobs=jobs, platform=platform.platform(),
                    source_sha256=hashlib.sha256(source.read_bytes()).hexdigest(),
                    binary_sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                    driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(), **stats)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("driver", type=Path)
    parser.add_argument("--groups", type=int, default=250000)
    parser.add_argument("--timeout", type=int, default=900)
    args = parser.parse_args()
    if not 1 <= args.groups <= (2**63 - 1) // 64 or args.timeout < 1:
        parser.error("invalid group count or timeout")
    print(json.dumps(run(args.driver.resolve(), args.groups, args.timeout), indent=2))
