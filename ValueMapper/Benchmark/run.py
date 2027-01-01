#!/usr/bin/env python3
"""Runs the ValueMapper variants alternately, round by round, for paired comparisons.

    python ValueMapper/Benchmark/run.py <out-dir> [--rounds 5] [--variants v127 v130 runtime ...]
                                        [--classes Flat Nested ...]

Writes <out-dir>/<variant>-run<N> (BenchmarkDotNet artifacts), logs and commit.txt. Run it from
a clean checkout on an otherwise idle machine on mains power. A finished run is not repeated.
"""
import argparse
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
HISTORICAL = HERE.parent / "Benchmark.Historical"
# name: (project directory, environment, filter prefix for a class, whether it has all libraries)
VARIANTS = {
    "v127": (HISTORICAL, {}, "*.{}Benchmarks.*", False),
    "v130": (HISTORICAL, {"ValueMapperBaseline": "1.3.0"}, "*.{}Benchmarks.*", False),
    "runtime": (HERE, {}, "*.{}Benchmarks.ValueMapper*", False),
    "disabled": (HERE, {"UseValueMapperGenerator": "intercept", "ValueMapperGeneration": "false"},
                 "*.{}Benchmarks.ValueMapper*", False),
    "registered": (HERE, {"UseValueMapperGenerator": "true"}, "*.{}Benchmarks.ValueMapper*", False),
    "intercepted": (HERE, {"UseValueMapperGenerator": "intercept"}, "*.{}Benchmarks.ValueMapper*", False),
    "libraries": (HERE, {"UseValueMapperGenerator": "intercept"}, "*.{}Benchmarks.*", True),
}
CLASSES = ["Flat", "Custom", "Nullable", "Nested", "Deep", "Order", "Collection", "Array",
           "Dictionary", "Conversion", "Bulk", "Concurrent", "ColdFlat", "ColdNested"]
# Only in Benchmark: a pair the generator has no registration for (#213)
DISPATCH = ["Unseen", "ColdUnseen"]


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--rounds", type=int, default=5)
    parser.add_argument("--variants", nargs="+", choices=list(VARIANTS), default=list(VARIANTS))
    parser.add_argument("--classes", nargs="+", default=CLASSES + DISPATCH)
    args = parser.parse_args()
    out = args.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=HERE, text=True).strip()
    record = out / "commit.txt"
    if record.exists() and record.read_text().strip() != commit:
        raise SystemExit(f"{out} holds results of another commit")
    record.write_text(commit + "\n")

    failed = 0
    for number in range(1, args.rounds + 1):
        for name in args.variants:
            directory, environment, pattern, _ = VARIANTS[name]
            target = out / f"{name}-run{number}"
            if (target / "done").exists():
                continue
            log = out / f"{name}-{number}.log"
            with open(log, "w", encoding="utf-8") as stream:
                code = subprocess.call(
                    ["dotnet", "run", "-c", "Release", "--", "--filter", *[pattern.format(c) for c in args.classes],
                     "--exporters", "json", "--artifacts", str(target)],
                    cwd=directory, env={**os.environ, **environment}, stdin=subprocess.DEVNULL,
                    stdout=stream, stderr=subprocess.STDOUT)
            print(f"round {number} {name}: exit {code}", flush=True)
            if code == 0:
                (target / "done").touch()
            else:
                failed += 1
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
