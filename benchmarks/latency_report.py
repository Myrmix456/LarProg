"""Compare process-level p99 estimates using paired bootstrap resampling."""
import argparse
import json
from pathlib import Path
from random import Random
from statistics import median


def compare(pair, seed=12345):
    a, b = ([row["p99_us"] for row in pair[key]["samples"]] for key in ("before", "after"))
    if len(a) != len(b) or len(a) < 30:
        raise ValueError("need at least 30 matching pairs")
    if min(a) <= 0 or min(b) < 0:
        raise ValueError("invalid or unresolved p99 for this clock")
    rng = Random(seed)
    ratios = []
    for _ in range(10000):
        indexes = rng.choices(range(len(a)), k=len(a))
        ratios.append(median(b[i] for i in indexes) / median(a[i] for i in indexes))
    ratios.sort()
    lo, hi = ratios[249], ratios[9749]
    return dict(before_us=median(a), after_us=median(b), ratio=median(b) / median(a),
                interval95=[lo, hi], status="regression" if lo > 1.05 else
                "within_limit" if hi <= 1.05 else "inconclusive")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    cases = json.loads(args.report.read_text(encoding="utf-8-sig"))["cases"]
    comparisons = {name: compare(pair) for name, pair in cases.items() if name.startswith("latency-")}
    if not comparisons:
        parser.error("no latency cases")
    print(json.dumps(comparisons, indent=2))
