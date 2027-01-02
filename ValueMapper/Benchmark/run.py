#!/usr/bin/env python3
"""Runs the ValueMapper variants alternately, round by round, for paired comparisons.

    python ValueMapper/Benchmark/run.py <out-dir> [--rounds 5] [--variants v127 v130 runtime ...]
                                        [--classes Flat Nested ...] [--profile full|quick|smoke]
                                        [--base <checkout> [--reject-below 0.05]] [--affinity MASK] [--dry-run]

Writes <out-dir>/<variant>-run<N> (BenchmarkDotNet artifacts), logs and commit.txt. With --base,
the same variant of another checkout runs beside each one as <variant>-base-run<N> (compare.py
reads both). Run it on an otherwise idle machine on mains power. A finished run is not repeated.
"""
import argparse
import hashlib
import os
import subprocess
from pathlib import Path

from compare import compare_dir, futile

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
    # The generated engine against the other build-time mappers and hand-written code
    "generators": (HERE, {"UseValueMapperGenerator": "intercept"},
                   [f"*.{{}}Benchmarks.{name}" for name in ("Manual", "ValueMapper", "Mapperly", "MapsterGenerated")], False),
}
CLASSES = ["Flat", "Custom", "Nullable", "Nested", "Deep", "Order", "Graph", "Collection", "Array",
           "Dictionary", "Conversion", "Bulk", "Concurrent",
           "ConcurrentNested", "ColdFlat", "ColdNested", "ColdCustom", "ColdConcurrent"]
# Only in Benchmark: a pair the generator has no registration for (#213)
DISPATCH = ["Unseen", "ColdUnseen"]
# Job arguments and default rounds. "full" is the only profile behind published figures and claims.
PROFILES = {
    "full": ([], 5),
    "quick": (["--warmupCount", "8", "--iterationCount", "12", "--iterationTime", "250"], 5),
    "smoke": (["--job", "Dry", "--stopOnFirstError"], 1),
}


def invocations(classes, profile):
    """(classes, job arguments). Cold classes define their own job, which the arguments would
    add to rather than replace, so a short profile runs them separately and unchanged."""
    arguments = PROFILES[profile][0]
    if not arguments:
        return [(classes, [])]
    warm = [c for c in classes if not c.startswith("Cold")]
    cold = [c for c in classes if c.startswith("Cold")]
    return [(group, extra) for group, extra in ((warm, arguments), (cold, [])) if group]


def revision(directory):
    """HEAD, plus a hash of uncommitted changes so that edited code is measured again."""
    def git(*arguments):
        return subprocess.check_output(["git", *arguments], cwd=directory)
    head = git("rev-parse", "HEAD").decode().strip()
    changes = git("status", "--porcelain")
    if changes:
        head += "+" + hashlib.sha1(changes + git("diff", "HEAD")).hexdigest()[:8]
    return head


def record(path, value, out):
    if path.exists() and path.read_text().strip() != value:
        raise SystemExit(f"{out} holds results of another {path.stem}")
    path.write_text(value + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("out", type=Path)
    parser.add_argument("--rounds", type=int, help="default: 5, or 1 for smoke")
    parser.add_argument("--variants", nargs="+", choices=list(VARIANTS), default=list(VARIANTS))
    parser.add_argument("--classes", nargs="+", default=CLASSES + DISPATCH)
    parser.add_argument("--profile", choices=list(PROFILES), default="full")
    parser.add_argument("--base", type=Path, help="checkout to compare this one against")
    parser.add_argument("--reject-below", type=float, metavar="GAIN",
                        help="with --base: stop once no benchmark can still be GAIN faster")
    parser.add_argument("--affinity", type=int, metavar="MASK",
                        help="pin benchmark processes to these logical processors, e.g. the performance cores")
    parser.add_argument("--dry-run", action="store_true", help="print the commands only")
    args = parser.parse_args()
    if args.reject_below is not None and not args.base:
        parser.error("--reject-below needs --base")
    out = args.out.resolve()
    sides = [("", HERE.parent)]
    if args.base:
        sides.append(("-base", args.base.resolve() / "ValueMapper"))
    if not args.dry_run:
        out.mkdir(parents=True, exist_ok=True)
        record(out / "commit.txt", revision(HERE), out)
        previous = out / "profile.txt"
        profile = args.profile + (f" affinity={args.affinity}" if args.affinity else "")
        # Directories written before profiles existed hold full runs
        if previous.exists() or profile != "full" or any(out.glob("*-run*")):
            if not previous.exists() and any(out.glob("*-run*")) and profile != "full":
                raise SystemExit(f"{out} holds results of another profile")
            record(previous, profile, out)
        if args.base:
            record(out / "base.txt", revision(args.base.resolve()), out)

    failed = 0
    for number in range(1, (args.rounds or PROFILES[args.profile][1]) + 1):
        for name in args.variants:
            directory, environment, pattern, _ = VARIANTS[name]
            # Reversed every other round, so drift within a round does not favour one side
            for suffix, root in sides if number % 2 else sides[::-1]:
                target = out / f"{name}{suffix}-run{number}"
                if (target / "done").exists():
                    continue
                commands = [["dotnet", "run", "-c", "Release", "--", "--filter",
                             *[p.format(c) for c in group for p in ([pattern] if isinstance(pattern, str) else pattern)], "--exporters", "json",
                             "--artifacts", str(target), *extra,
                             *(["--affinity", str(args.affinity)] if args.affinity else [])]
                            for group, extra in invocations(args.classes, args.profile)]
                if args.dry_run:
                    for command in commands:
                        print(root / directory.name, " ".join(command))
                    continue
                code = 0
                with open(out / f"{name}{suffix}-{number}.log", "w", encoding="utf-8") as stream:
                    for command in commands:
                        code = code or subprocess.call(
                            command, cwd=root / directory.name, env={**os.environ, **environment},
                            stdin=subprocess.DEVNULL, stdout=stream, stderr=subprocess.STDOUT)
                print(f"round {number} {name}{suffix}: exit {code}", flush=True)
                if code == 0:
                    (target / "done").touch()
                else:
                    failed += 1
        if args.reject_below is not None and not args.dry_run and not failed:
            results = compare_dir(out)
            if results and all(futile(r, args.reject_below) for r in results.values()):
                print(f"rejected after round {number}: nothing can still gain {args.reject_below:.0%}")
                return 3
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
