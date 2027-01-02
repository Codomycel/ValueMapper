#!/usr/bin/env python3
"""Runs rounds of run.py until every scenario is decided, adding rounds only where needed.

    python ValueMapper/Benchmark/adaptive.py <out-dir> [--runner <checkout>/ValueMapper/Benchmark/run.py]
                                             [--profile quick] [--affinity MASK]

The rule is fixed before measuring. Every class gets three rounds. A scenario is decided early only
when the 90% interval lies wholly more than 10% away from 1, for the generated mapping against both
the fastest other library and 1.2.7. Anything closer, including equivalence, gets five rounds, and
what is still undecided after five is reported as inconclusive.
"""
import argparse
import subprocess
import sys
from pathlib import Path

from report import read_run
from stats import interval

HERE = Path(__file__).resolve().parent
VARIANTS = ["libraries", "runtime", "v127", "v130"]
OTHERS = ("Mapperly", "MapsterGenerated", "Mapster", "AutoMapper")
FIRST, LAST, CLEAR = 3, 5, 1.10


def load(out):
    """{(suite, scenario, method): {round: mean}} of the finished runs."""
    data = {}
    for suite in VARIANTS:
        for directory in out.glob(f"{suite}-run*"):
            if (directory / "done").exists():
                number = int(directory.name.rsplit("-run", 1)[1])
                for (scenario, method), row in read_run(directory)[0].items():
                    data.setdefault((suite, scenario, method), {})[number] = row["mean"]
    return data


def decided(mine, other):
    """True when no further round is wanted for this comparison."""
    rounds = sorted(mine.keys() & other.keys())
    if len(rounds) >= LAST:
        return True
    if len(rounds) < FIRST:
        return False
    _, low, high = interval([mine[r] for r in rounds], [other[r] for r in rounds])
    return low > CLEAR or high < 1 / CLEAR


def undecided(data):
    """Benchmark classes holding a scenario that needs another round."""
    classes = set()
    for (suite, scenario, method), mine in data.items():
        if suite != "libraries" or method not in ("ValueMapper", "ValueMapper_MapList_Parallel"):
            continue
        others = [data[key] for name in OTHERS if (key := ("libraries", scenario, name)) in data]
        against = [min(others, key=lambda rows: sum(rows.values()) / len(rows))] if others else []
        if ("v127", scenario, method) in data:
            against.append(data[("v127", scenario, method)])
        if not all(decided(mine, other) for other in against):
            classes.add(scenario.rstrip("0123456789"))
    return sorted(classes)


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--runner", type=Path, default=HERE / "run.py")
    parser.add_argument("--profile", default="quick")
    parser.add_argument("--affinity", type=int)
    args = parser.parse_args()
    out = args.out.resolve()
    for number in range(1, LAST + 1):
        classes = []
        if number > FIRST:
            classes = undecided(load(out))
            if not classes:
                print("every scenario is decided", flush=True)
                break
        print(f"round {number}: {' '.join(classes) or 'all classes'}", flush=True)
        code = subprocess.call(
            [sys.executable, "-B", str(args.runner), str(out), "--rounds", str(number),
             "--profile", args.profile, "--variants", *VARIANTS,
             *(["--classes", *classes] if classes else []),
             *(["--affinity", str(args.affinity)] if args.affinity else [])])
        if code:
            return code
    print("still undecided: " + (" ".join(undecided(load(out))) or "none"), flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
