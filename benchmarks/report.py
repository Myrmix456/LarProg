"""Write a Markdown dashboard and optionally compare two matching benchmark runs."""
import argparse
import json
import math
from pathlib import Path
from statistics import median, geometric_mean

UNITS = {"wall_ms": "ms", "peak_bytes": "bytes", "cpu_ms": "ms"}


def stats(samples):
    if not isinstance(samples, list) or not samples or any(type(x) not in (int, float) or not math.isfinite(x) or x < 0
                          for x in samples):
        raise ValueError("invalid or empty sample series")
    center = median(samples)
    return center, median(abs(x - center) for x in samples)


def validate(data):
    if data["schema"] != 1 or not data["cases"] or not data["builds"] or data["runs"] < 1:
        raise ValueError("invalid benchmark schema")
    counts = {len(build.get("repeat_ms", [])) for build in data["builds"].values()}
    if len(counts) != 1:
        raise ValueError("inconsistent rebuild counts")
    for build in data["builds"].values():
        stats([build["build_ms"], build["binary_bytes"]])
        if "repeat_ms" in build:
            stats(build["repeat_ms"])
        if not build["binary_bytes"]:
            raise ValueError("empty executable")
    for case in data["cases"].values():
        if case["samples"].keys() != data["builds"].keys():
            raise ValueError("missing language")
        for rows in case["samples"].values():
            if len(rows) != data["runs"]:
                raise ValueError("missing samples")
            for key in UNITS:
                center, _ = stats([row[key] for row in rows])
                if key != "cpu_ms" and not center:
                    raise ValueError("invalid time or peak memory")
    for phases in data.get("profile_us", {}).values():
        for samples in phases.values():
            if len(samples) != data["runs"]:
                raise ValueError("missing phase samples")
            stats(samples)


def compatible(before, after):
    for key in ("machine", "quick", "warmups", "runs"):
        if before[key] != after[key]:
            raise ValueError(f"incompatible {key}")
    def tools(data):
        return {k: v for k, v in data["tools"].items() if k != "LP"}
    if tools(before) != tools(after):
        raise ValueError("different external toolchains")
    for key in ("builds", "cases"):
        if before[key].keys() != after[key].keys():
            raise ValueError(f"different {key}")
    for lang, build in after["builds"].items():
        if len(build.get("repeat_ms", [])) != len(before["builds"][lang].get("repeat_ms", [])):
            raise ValueError("different rebuild counts")
        for key in ("source_sha256", "steps"):
            if before["builds"][lang][key] != build[key]:
                raise ValueError(f"different {lang} {key}")
    for name, case in after["cases"].items():
        for key in ("input", "answer"):
            if before["cases"][name][key] != case[key]:
                raise ValueError(f"different {name} {key}")


def series(data):
    for lang, build in data["builds"].items():
        yield (lang, "build", "binary_bytes"), [build["binary_bytes"]]
        yield (lang, "build", "build_ms"), [build["build_ms"]]
        if "repeat_ms" in build:
            yield (lang, "build", "repeat_ms"), build["repeat_ms"]
    for name, case in data["cases"].items():
        for lang, rows in case["samples"].items():
            for key in UNITS:
                yield (lang, name, key), [row[key] for row in rows]
    for task, phases in data.get("profile_us", {}).items():
        for phase, values in phases.items():
            yield ("LP", "compiler/" + task, phase + "_us"), values


def compare(before, after, threshold):
    compatible(before, after)
    previous = dict(series(before))
    current = dict(series(after))
    # A baseline created before profiling was available still covers runtime
    # and build metrics. Newly introduced phases have no historical values.
    if "profile_us" not in before:
        current = {key: values for key, values in current.items() if not key[1].startswith("compiler/")}
    if previous.keys() != current.keys():
        raise ValueError("different profile phases")
    changes = []
    for key, values in current.items():
        lang, case, metric = key
        a, mad_a = stats(previous[key])
        b, mad_b = stats(values)
        percent = (b - a) * 100 / a if a else None
        status = "stable"
        if metric != "binary_bytes" and (len(values) < 3 or not a or not b):
            status = "informational"
        elif abs(percent) > threshold:
            if abs(b - a) <= 3 * max(mad_a, mad_b):
                status = "noisy"
            else:
                status = "regression" if b > a else "improvement"
        changes.append(dict(language=lang, case=case, metric=metric, before=a, after=b,
                            mad_before=mad_a, mad_after=mad_b, percent=percent, status=status))
    return changes


def markdown(data, changes, threshold):
    langs = list(data["builds"])
    machine = data["machine"]
    lines = ["# LarProg benchmark report", "",
             f"{data['created']} · {machine['os']} · {machine['cpu']}",
             "", " · ".join(f"{k} {v}" if not v.lower().startswith(k.lower() + " ") else v
                             for k, v in data["tools"].items()), "",
             f"Warmups {data['warmups']} · samples {data['runs']} · "
             + ("smoke inputs" if data["quick"] else "standard inputs"), ""]
    if changes:
        regressions = [c for c in changes if c["status"] == "regression"]
        lines += [f"## Baseline comparison · {len(regressions)} regressions", "",
                  f"Threshold {threshold:g}% and more than three median absolute deviations (MAD). "
                  "Single build times, zero medians and timings with fewer than three samples are informational.", "",
                  "| Language | Case | Metric | Before | After | Change | Status |",
                  "| --- | --- | --- | ---: | ---: | ---: | --- |"]
        for c in sorted(changes, key=lambda x: x["status"] != "regression"):
            if c["status"] == "stable":
                continue
            delta = "n/a" if c["percent"] is None else f"{c['percent']:+.2f}%"
            lines.append(f"| {c['language']} | {c['case']} | {c['metric']} | {c['before']:.3f} "
                         f"| {c['after']:.3f} | {delta} | {c['status']} |")
        lines.append("")
    lines += ["## Build measurements", "", "One build per language, with existing caches.", "",
              "| Language | Build (ms) | Binary (bytes) |", "| --- | ---: | ---: |"]
    for lang, row in data["builds"].items():
        lines.append(f"| {lang} | {row['build_ms']:.2f} | {row['binary_bytes']} |")
    repeats = len(data["builds"][langs[0]].get("repeat_ms", []))
    if repeats:
        lines += ["", f"Rebuilds after initial build · {repeats} fresh output directories per language",
                  "", "| Language | Median (ms) | MAD (ms) |", "| --- | ---: | ---: |"]
        for lang, row in data["builds"].items():
            center, mad = stats(row["repeat_ms"])
            lines.append(f"| {lang} | {center:.2f} | {mad:.2f} |")
    for field, title in [("wall_ms", "Wall time including startup (ms)"),
                         ("cpu_ms", "Process CPU time (ms)"), ("peak_bytes", "Peak memory (MiB)")]:
        divisor = 1048576 if field == "peak_bytes" else 1
        lines += ["", f"## {title}", "", "Median ± MAD", "",
                  "| Case | " + " | ".join(langs) + " |", "| --- |" + " ---: |" * len(langs)]
        ratios = {lang: [] for lang in langs if lang != "LP"}
        for name, case in data["cases"].items():
            cells = {}
            centers = {}
            for lang in langs:
                center, mad = stats([x[field] / divisor for x in case["samples"][lang]])
                cells[lang] = f"{center:.3f} ± {mad:.3f}"
                centers[lang] = center
            lines.append(f"| {name} | " + " | ".join(cells.values()) + " |")
            if name != "startup" and centers.get("LP"):
                for lang, values in ratios.items():
                    if centers[lang]:
                        values.append(centers["LP"] / centers[lang])
        if field != "cpu_ms" and not data["quick"]:
            for lang, values in ratios.items():
                if values:
                    lines += ["", f"Geometric mean LP / {lang} excluding startup · {geometric_mean(values):.3f}×. "
                              "Lower values favor LP."]
    for name, phases in data.get("profile_us", {}).items():
        lines += ["", f"## Compiler profile · {name}", "", "| Phase | Median (µs) | MAD (µs) |",
                  "| --- | ---: | ---: |"]
        for phase, samples in sorted(phases.items(), key=lambda item: -median(item[1])):
            center, mad = stats(samples)
            lines.append(f"| {phase} | {center:g} | {mad:g} |")
    return "\n".join(lines) + "\n"


def load(path):
    data = json.loads(path.read_text(encoding="utf8"))
    validate(data)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("current", type=Path)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--threshold", type=float, default=10)
    parser.add_argument("--fail-on-regression", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("build/report.md"))
    parser.add_argument("--json", type=Path, help="write all compared metrics as JSON")
    args = parser.parse_args()
    if args.fail_on_regression and not args.baseline:
        parser.error("--fail-on-regression requires --baseline")
    if not math.isfinite(args.threshold) or args.threshold < 0:
        parser.error("threshold must be finite and nonnegative")
    inputs = {p.resolve() for p in (args.current, args.baseline) if p}
    outputs = [p.resolve() for p in (args.output, args.json) if p]
    if inputs.intersection(outputs) or len(outputs) != len(set(outputs)):
        parser.error("choose separate files for inputs and outputs")
    try:
        current = load(args.current)
        baseline = load(args.baseline) if args.baseline else None
        changes = compare(baseline, current, args.threshold) if baseline else []
        report = markdown(current, changes, args.threshold)
        if baseline:
            report += f"\nBaseline measured {baseline['created']}.\n"
            if "profile_us" in current and "profile_us" not in baseline:
                report += "No baseline for compiler phases. Phase timings are informational.\n"
    except (OSError, KeyError, TypeError, ValueError, OverflowError) as error:
        parser.error(str(error))
    failures = sum(row["status"] == "regression" for row in changes)
    args.output.parent.mkdir(exist_ok=True, parents=True)
    args.output.write_text(report, encoding="utf8")
    if args.json:
        args.json.parent.mkdir(exist_ok=True, parents=True)
        summary = {"threshold_percent": args.threshold, "regressions": failures,
                   "baseline": baseline["created"] if baseline else None,
                   "current": current["created"], "changes": changes}
        args.json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf8")
    print(args.output)
    if baseline:
        print(f"{failures} regression(s)")
    return int(args.fail_on_regression and failures > 0)


if __name__ == "__main__":
    raise SystemExit(main())
