#!/usr/bin/env python3
"""Candidate against base, from the paired runs of `run.py --base`.

    python ValueMapper/Benchmark/compare.py <out-dir>

Exits 1 when a benchmark is slower by more than the margin with confidence. "inconclusive" is not
evidence of no regression.
"""
import sys
from pathlib import Path

from report import read_run
from stats import MARGIN, interval, verdict


def compare(candidate, base):
    """{benchmark: (ratio, low, high, verdict)} from {round: {benchmark: mean}} for each side.
    Only rounds holding a benchmark on both sides count, and three are needed."""
    rounds = sorted(candidate.keys() & base.keys())
    results = {}
    for key in sorted({k for r in rounds for k in candidate[r]}):
        pairs = [(candidate[r][key], base[r][key]) for r in rounds if key in candidate[r] and key in base[r]]
        if len(pairs) >= 3:
            mine, other = map(list, zip(*pairs))
            results[key] = (*interval(mine, other), verdict(mine, other))
    return results


def futile(results, gain):
    """True when even the optimistic end of every interval falls short of the wanted gain.
    Only for giving up on a change: it never supports a claim."""
    return bool(results) and all(low > 1 - gain for _, low, _, _ in results.values())


def load(out, name):
    """{round: {benchmark: mean}} of the finished runs <name>-run<N>."""
    return {int(d.name.rsplit("-run", 1)[1]): {k: v["mean"] for k, v in read_run(d)[0].items()}
            for d in out.glob(f"{name}-run*") if (d / "done").exists()}


def compare_dir(out):
    """{variant: compare(...)} for every variant that has base runs."""
    names = sorted({d.name.rsplit("-base-run", 1)[0] for d in out.glob("*-base-run*")})
    return {n: r for n in names if (r := compare(load(out, n), load(out, f"{n}-base")))}


def main():
    results = compare_dir(Path(sys.argv[1]))
    if not results:
        raise SystemExit("no benchmark has three paired rounds")
    regressed = False
    for variant, rows in results.items():
        print(f"\n{variant}: candidate / base (90% interval)")
        for (scenario, method), (ratio, low, high, result) in rows.items():
            regressed |= low > MARGIN
            print(f"  {scenario:<14} {method:<30} {ratio:6.3f}  [{low:.3f}, {high:.3f}]  {result}")
    return 1 if regressed else 0


if __name__ == "__main__":
    raise SystemExit(main())
