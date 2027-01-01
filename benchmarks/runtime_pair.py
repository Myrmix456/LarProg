"""Alternate two directories of prebuilt LarProg runtime workloads."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
from statistics import median

from latency import expected, sample
from measure import measure


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--backlog", type=int, default=100000)
    parser.add_argument("--batches", type=int, default=100)
    args = parser.parse_args()
    if min(args.runs, args.backlog, args.batches) <= 0:
        parser.error("counts must be positive")
    checks = [expected(i) for i in range(4096)]
    report = dict(platform=platform.platform(), runs=args.runs, backlog=args.backlog,
                  batches=args.batches, events=16384, batch=64, cases={})
    for name, count, limits in (("latency", None, (1, 2, 4)),
                                ("backlog", args.backlog, (1, 4)),
                                ("fork_join", args.batches, (4,))):
        for limit in limits:
            os.environ["LARPROG_WORKERS"] = str(limit)
            pair = report["cases"][f"{name}-{limit}"] = {}
            filename = name + (".exe" if os.name == "nt" else "")
            paths = {key: folder.resolve() / filename for key, folder in
                     (("before", args.before), ("after", args.after))}
            for key, path in paths.items():
                pair[key] = dict(sha256=sha256(path.read_bytes()).hexdigest(), samples=[])
            for rep in range(args.runs + 1):
                for key in list(paths)[::1 if rep % 2 else -1]:
                    path = paths[key]
                    if count is None:
                        stats = sample(path, report["events"], report["batch"], 120, checks, False)
                    else:
                        data = f"{count}\n".encode()
                        out, err, stats = measure([path], data, path.parent, 120)
                        if err or out.strip() != data.strip():
                            raise RuntimeError((name, key, out, err))
                    if rep:
                        pair[key]["samples"].append(stats)
            for variant in pair.values():
                samples = variant["samples"]
                variant["median"] = {k: median(s[k] for s in samples) for k in samples[0]}
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
