"""Builds every benchmark table and chart from one dataset.

    python report.py collect <runs-dir>   # BenchmarkDotNet JSON -> documentation/benchmarks/dataset.json
    python report.py render               # dataset.json -> reports, charts and the README summary
    python report.py baseline <runs-dir>  # run.py v127 and v130 runs -> documentation/benchmarks/baseline.json

<runs-dir> is a run.py output with the libraries, runtime, v127 and v130 variants, and commit.txt.
"""
import glob
import json
import math
import os
import platform
import statistics
import sys
from pathlib import Path

from stats import verdict

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "documentation" / "benchmarks"
DATASET = OUT / "dataset.json"
VERSIONS = {"AutoMapper": "17.0.0", "Mapster": "10.0.16", "Mapster build-time": "Mapster.Tool 10.0.16",
            "Mapperly": "4.3.1"}
SUITES = ("libraries", "runtime", "v127", "v130")
# The two ways this source tree can run
PREVIEW = "1.4.0-preview.1"  # the version the measured source tree is released as
GENERATED, RUNTIME = "ValueMapper 1.4 preview generated", "ValueMapper 1.4 preview runtime"
OLD, PUBLISHED = "ValueMapper 1.2.7", "ValueMapper 1.3.0"
# What is ranked, and where each is measured
SUBJECTS = {
    GENERATED: ("libraries", "ValueMapper"),
    RUNTIME: ("runtime", "ValueMapper"),
    "Mapperly": ("libraries", "Mapperly"),
    "Mapster build-time": ("libraries", "MapsterGenerated"),
    "Mapster": ("libraries", "Mapster"),
    "AutoMapper": ("libraries", "AutoMapper"),
}
RELEASES = {OLD: ("v127", "ValueMapper"), PUBLISHED: ("v130", "ValueMapper")}
SUBJECTS.update(RELEASES)  # the published releases are ranked too
MANUAL = ("libraries", "Manual")
PARALLEL, SEQUENTIAL = "ValueMapper_MapList_Parallel", "ValueMapper_Sequential"

# key: (title, plain description)
SCENARIOS = {
    "Flat": ("Simple object", "seven plain properties"),
    "Custom": ("Renamed and ignored properties", "two renamed, one ignored"),
    "Nullable": ("Nullable values", "five optional values"),
    "Nested": ("Nested objects", "two levels"),
    "Deep": ("Deeply nested objects", "five levels"),
    "Order": ("Order with lines", "nested customer and ten order lines"),
    "Graph10": ("Object graph: 10 orders", "orders with customers and lines"),
    "Graph100": ("Object graph: 100 orders", "orders with customers and lines"),
    "Graph1000": ("Object graph: 1,000 orders", "orders with customers and lines"),
    "Collection": ("Collections", "a text list, a number array and a converted list"),
    "Array": ("Array of objects", "100 objects into an array"),
    "Dictionary": ("Dictionaries", "two dictionaries of 50 entries"),
    "Conversion": ("Type conversions", "nine converted values"),
    "Bulk100": ("Bulk: 100 objects", "a list of 100"),
    "Bulk1000": ("Bulk: 1,000 objects", "a list of 1,000"),
    "Bulk10000": ("Bulk: 10,000 objects", "a list of 10,000"),
    "Concurrent": ("Concurrent use", "every processor core mapping at once, per object"),
    "ColdFlat": ("First use: simple object", "first call in a new process"),
    "ColdNested": ("First use: nested object", "first call in a new process"),
    "ConcurrentNested": ("Concurrent use: nested", "every processor core mapping at once, per object"),
    "ColdCustom": ("First use: renamed and ignored", "first call in a new process"),
    "ColdConcurrent": ("First use: all cores at once", "one first call per processor in a new process"),
}
# Why 1.2.7 has no comparable figure, or what its figure means.
V127_MISSING = {
    "Graph10": "1.2.7 returns a wrong result (no orders copied)",
    "Graph100": "1.2.7 returns a wrong result (no orders copied)",
    "Graph1000": "1.2.7 returns a wrong result (no orders copied)",
    "Collection": "1.2.7 returns a wrong result (converted list left null)",
    "Conversion": "1.2.7 returns a wrong result (several values left empty)",
    "Nullable": "1.2.7 returns a wrong result (every value null)",
    "Order": "1.2.7 returns a wrong result (status and order lines not copied)",
}
V127_NOTES = {
    "Dictionary": "1.2.7 did not copy: it shared the source dictionaries, so it did less work",
    "Array": "1.2.7 has no MapToArray; MapList(...).ToArray() was measured",
}


# BenchmarkDotNet measures allocations in an extra, already-warm invocation, so first-use
# scenarios have no meaningful memory figure.
def has_memory(scenario):
    return not scenario.startswith("Cold")


def key_of(bench):
    name = bench["Type"].removesuffix("Benchmarks")
    params = bench.get("Parameters") or ""
    return name + params.split("=")[1] if params.startswith("Count=") else name


def memory(m):
    per_thousand = 1000 / m["TotalOperations"]
    return {"bytes": m["BytesAllocatedPerOperation"], "gen0": m["Gen0Collections"] * per_thousand,
            "gen1": m["Gen1Collections"] * per_thousand, "gen2": m["Gen2Collections"] * per_thousand}


def read_run(directory):
    rows, host = {}, None
    files = glob.glob(str(Path(directory) / "results" / "*-report-full-compressed.json"))
    for file in files:
        data = json.loads(Path(file).read_text(encoding="utf-8-sig"))
        host = data["HostEnvironmentInfo"]
        for bench in data["Benchmarks"]:
            s, m = bench["Statistics"], bench.get("Memory")
            if s is None:
                raise SystemExit(f"Failed benchmark in {file}: {bench['FullName']}")
            rows[(key_of(bench), bench["Method"])] = {
                "mean": s["Mean"], "median": s["Median"], "stddev": s["StandardDeviation"],
                "stderr": s["StandardError"], "error": s["ConfidenceInterval"]["Margin"], "n": s["N"],
                **(memory(m) if m else {}),
            }
    return rows, host


def collect(runs_dir):
    runs_dir = Path(runs_dir)
    dataset = {"commit": (runs_dir / "commit.txt").read_text().strip(), "versions": VERSIONS, "results": []}
    for suite in SUITES:
        runs = {}
        for directory in runs_dir.glob(f"{suite}-run*"):
            if (directory / "done").exists():
                rows, host = read_run(directory)
                number = int(directory.name.rsplit("-run", 1)[1])
                for key, row in rows.items():
                    runs.setdefault(key, {})[number] = {"round": number, **row}
                dataset["host"] = {**host, **hardware()}
        if not runs:
            raise SystemExit(f"{suite}: no finished runs")
        for (scenario, method), found in sorted(runs.items()):
            if len(found) < 3:
                raise SystemExit(f"{suite} {scenario} {method}: need 3 runs, found {len(found)}")
            each = [found[number] for number in sorted(found)]
            dataset["results"].append({
                "suite": suite, "scenario": scenario, "method": method,
                "mean": statistics.fmean(r["mean"] for r in each),
                "low": min(r["mean"] for r in each), "high": max(r["mean"] for r in each),
                "bytes": statistics.fmean(r["bytes"] for r in each),
                "runs": each,
            })
    OUT.mkdir(parents=True, exist_ok=True)
    DATASET.write_text(json.dumps(dataset, indent=1), encoding="utf-8")
    print(f"{len(dataset['results'])} results -> {DATASET}")


def hardware():
    """What BenchmarkDotNet may report as unknown."""
    name = platform.processor()
    if sys.platform == "win32":
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as key:
            name = winreg.QueryValueEx(key, "ProcessorNameString")[0].strip()
    elif Path("/proc/cpuinfo").exists():
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                name = line.split(":", 1)[1].strip()
                break
    return {"ProcessorName": name, "LogicalCoreCount": os.cpu_count()}


def baseline(runs_dir):
    """Freezes the published releases' figures with the environment they were measured in."""
    runs_dir = Path(runs_dir)
    dataset = {"commit": (runs_dir / "commit.txt").read_text().strip(), "results": []}
    for suite in ("v127", "v130"):
        runs = []
        for directory in sorted(runs_dir.glob(f"{suite}-run*")):
            rows, host = read_run(directory)
            runs.append(rows)
            dataset["host"] = {**host, **hardware()}
        if len(runs) < 5 or any(run.keys() != runs[0].keys() for run in runs):
            raise SystemExit(f"{suite}: need 5 complete runs of the same benchmarks, found {len(runs)}")
        for scenario, method in sorted(runs[0]):
            each = [run[(scenario, method)] for run in runs]
            dataset["results"].append({
                "suite": suite, "scenario": scenario, "method": method,
                "mean": statistics.fmean(r["mean"] for r in each),
                "bytes": statistics.fmean(r["bytes"] for r in each),
                "runs": [r["mean"] for r in each],
            })
    target = OUT / "baseline.json"
    target.write_text(json.dumps(dataset, indent=1), encoding="utf-8")
    print(f"{len(dataset['results'])} results -> {target}")


def time(ns):
    for limit, unit, scale in ((1e3, "ns", 1), (1e6, "µs", 1e3), (math.inf, "ms", 1e6)):
        if ns < limit:
            value = ns / scale
            return f"{value:.1f} {unit}" if value >= 10 else f"{value:.2f} {unit}"


def size(b):
    return f"{b:,.0f} B" if b < 1024 else f"{b / 1024:,.1f} KB" if b < 1024 ** 2 else f"{b / 1024 ** 2:,.2f} MB"


def rate(ns):
    ops = 1e9 / ns
    return f"{ops / 1e6:,.1f} M/s" if ops >= 1e6 else f"{ops / 1e3:,.1f} K/s" if ops >= 1e3 else f"{ops:,.0f}/s"


def table(header, rows):
    return "\n".join(["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
                     + ["| " + " | ".join(row) + " |" for row in rows]) + "\n"


class Data:
    def __init__(self):
        self.raw = json.loads(DATASET.read_text(encoding="utf-8"))
        self.index = {(r["suite"], r["scenario"], r["method"]): r for r in self.raw["results"]}
        self.scenarios = [s for s in SCENARIOS if self.get(s, "hand-written")]

    def get(self, scenario, subject):
        # A wrong result did less work, so its time is not a comparison
        if subject == OLD and scenario in V127_MISSING:
            return None
        suite, method = MANUAL if subject == "hand-written" else SUBJECTS[subject]
        if method == "ValueMapper" and scenario.startswith("Bulk"):
            method = PARALLEL
        return self.index.get((suite, scenario, method))

    def ranked(self, scenario, field="mean"):
        """[(position, subject, row)]; a position is shared only when equivalence with its first holder is shown (stats.py)."""
        rows = sorted(((s, self.get(scenario, s)) for s in SUBJECTS if self.get(scenario, s)),
                      key=lambda x: x[1][field])
        result, leader = [], None
        for i, (subject, row) in enumerate(rows):
            if leader is not None:
                if field == "mean":
                    tied = verdict(*paired(row, leader)) == "equivalent"
                else:
                    tied = round(row[field]) == round(leader[field])
            if leader is not None and tied:
                position = result[-1][0]
            else:
                position, leader = i + 1, row
            result.append((position, subject, row))
        return result

    def position(self, scenario, subject=GENERATED, field="mean"):
        ranked = self.ranked(scenario, field)
        mine = next(p for p, name, _ in ranked if name == subject)
        return mine, sum(p == mine for p, _, _ in ranked) > 1

    def fastest_other(self, scenario):
        """The fastest of the other libraries."""
        return next((name, row) for _, name, row in self.ranked(scenario) if not name.startswith("ValueMapper"))

    def against_fastest(self, scenario, subject=GENERATED):
        """(other library, ratio of times, verdict)."""
        name, other = self.fastest_other(scenario)
        mine = self.get(scenario, subject)
        return name, mine["mean"] / other["mean"], verdict(*paired(mine, other))


def paired(row, other):
    """Per-round means of two benchmarks, over the rounds that measured both."""
    mine, theirs = ({r["round"]: r["mean"] for r in x["runs"]} for x in (row, other))
    rounds = sorted(mine.keys() & theirs.keys())
    return [mine[n] for n in rounds], [theirs[n] for n in rounds]


def ordinal(position):
    return {1: "1st", 2: "2nd", 3: "3rd"}.get(position, f"{position}th")


def place(position, tied):
    return f"joint {ordinal(position)}" if tied else ordinal(position)


def svg(panels, width=760, legend=None):
    """Horizontal bars. panels: [(title, [(label, value, text, highlighted)])], each with its own scale."""
    accent, other, ink, muted, surface = "#2a78d6", "#b9b7b0", "#0b0b0b", "#52514e", "#fcfcfb"
    y, body = 16, []
    if legend:
        x = 16
        for label, highlighted in legend:
            body.append(f'<rect x="{x}" y="{y}" width="12" height="12" rx="3" fill="{accent if highlighted else other}"/>'
                        f'<text x="{x + 18}" y="{y + 10}" fill="{muted}">{label}</text>')
            x += 40 + 7 * len(label)
        y += 28
    left, right = 250, 110
    for title, bars in panels:
        body.append(f'<text x="16" y="{y + 12}" font-weight="600" fill="{ink}">{title}</text>')
        y += 22
        top = max(value for _, value, _, _ in bars) or 1
        for label, value, text, highlighted in bars:
            length = max(2, (width - left - right) * value / top)
            weight = ' font-weight="600"' if highlighted else ""
            body.append(
                f'<text x="{left - 8}" y="{y + 12}" text-anchor="end" fill="{muted}"{weight}>{label}</text>'
                f'<path d="M{left} {y}h{length - 2 if length > 4 else 0:.1f}q4 0 4 4v8q0 4-4 4H{left}z" '
                f'fill="{accent if highlighted else other}"><title>{label}: {text}</title></path>'
                f'<text x="{left + length + 10:.1f}" y="{y + 12}" fill="{ink}"{weight}>{text}</text>')
            y += 20
        y += 14
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{y}" viewBox="0 0 {width} {y}" '
            f'font-family="system-ui,-apple-system,Segoe UI,sans-serif" font-size="12" role="img">'
            f'<rect width="100%" height="100%" rx="6" fill="{surface}"/>{"".join(body)}</svg>\n')


def charts(d):
    for name, field, fmt in (("competitive-time", "mean", time), ("competitive-memory", "bytes", size)):
        panels = []
        for s in d.scenarios:
            if field == "bytes" and not has_memory(s):
                continue
            bars = [(subject, row[field], fmt(row[field]), subject in (GENERATED, RUNTIME))
                    for _, subject, row in d.ranked(s, field)]
            manual = d.get(s, "hand-written")
            bars.append(("hand-written (reference)", manual[field], fmt(manual[field]), False))
            panels.append((SCENARIOS[s][0], bars))
        (OUT / f"{name}.svg").write_text(svg(panels), encoding="utf-8")
    panels = []
    for s in d.scenarios:
        old, new = d.get(s, OLD), d.get(s, GENERATED)
        if old and new:
            star = " *" if s in V127_NOTES else ""
            panels.append((SCENARIOS[s][0] + star, [("1.2.7", old["mean"], time(old["mean"]), False),
                                                    ("generated", new["mean"], time(new["mean"]), True)]))
    (OUT / "history-time.svg").write_text(
        svg(panels, legend=[("1.2.7", False), ("generated", True)]), encoding="utf-8")


def history_rows(d):
    for s in d.scenarios:
        if d.get(s, GENERATED):
            yield s, d.get(s, OLD), d.get(s, GENERATED)


def change(old, new):
    """Plain wording for a time change."""
    if verdict(*paired(new, old)) in ("equivalent", "inconclusive"):
        return "no clear change"
    ratio = old["mean"] / new["mean"]
    return f"{ratio:.1f}× faster" if ratio >= 1 else f"{1 / ratio:.1f}× slower"


def history_table(d, detailed):
    header = ["Scenario", "1.2.7", "1.3.0", "New, runtime", "New, generated", "Generated against 1.2.7"]
    if detailed:
        header += ["Time reduction", "Memory 1.2.7", "Memory generated", "Throughput 1.2.7", "Throughput generated"]
    rows = []
    for s, old, new in history_rows(d):
        published, runtime = d.get(s, PUBLISHED), d.get(s, RUNTIME)
        row = [SCENARIOS[s][0] + (" *" if s in V127_NOTES else ""),
               time(old["mean"]) if old else "not comparable",
               time(published["mean"]) if published else "–", time(runtime["mean"]) if runtime else "–",
               time(new["mean"]), change(old, new) if old else "newly correct"]
        if detailed:
            memory = has_memory(s)
            row += [f"{(1 - new['mean'] / old['mean']) * 100:.0f}%" if old else "–",
                    size(old["bytes"]) if old and memory else "–", size(new["bytes"]) if memory else "–",
                    rate(old["mean"]) if old else "–", rate(new["mean"])]
        rows.append(row)
    return table(header, rows)


def history_notes():
    lines = [f"- {SCENARIOS[k][0]}: {v}." for k, v in V127_MISSING.items()]
    lines += [f"- {SCENARIOS[k][0]} (*): {v}." for k, v in V127_NOTES.items()]
    return "\n".join(lines) + "\n"


def ranking_table(d):
    rows = []
    for s in d.scenarios:
        if not d.get(s, GENERATED):
            continue
        other, ratio, outcome = d.against_fastest(s)
        longer = f"{ratio:.1f}× as long" if ratio >= 2 else f"{(ratio - 1) * 100:.0f}% longer"
        gap = {"equivalent": "equivalent", "faster": "ValueMapper is faster"}.get(outcome) or (
            ("lower mean" if ratio < 1 else longer) + (", not conclusive" if outcome == "inconclusive" else ""))
        memory = place(*d.position(s, GENERATED, "bytes")) if has_memory(s) else "not measured"
        rows.append([SCENARIOS[s][0], time(d.get(s, GENERATED)["mean"]), other, gap,
                     f"{place(*d.position(s))} of {len(d.ranked(s))}", memory])
    return table(["Scenario", "ValueMapper (generated)", "Fastest other library", "Difference",
                  "Speed rank", "Memory rank"], rows)


def counts(d):
    outcomes = [d.against_fastest(s)[2] for s in d.scenarios if d.get(s, GENERATED)]
    return (f"Against the fastest other library in each of {len(outcomes)} scenarios, ValueMapper's generated "
            f"mapping is faster in {outcomes.count('faster')}, equivalent in {outcomes.count('equivalent')}, "
            f"slower in {outcomes.count('slower')} and not conclusively different in {outcomes.count('inconclusive')}.")


def memory_counts(d):
    """Memory is a success criterion of its own, judged against the other libraries."""
    gaps = []
    measured = [s for s in d.scenarios if d.get(s, GENERATED) and has_memory(s)]
    for s in measured:
        lowest = min(round(d.get(s, name)["bytes"]) for name in SUBJECTS
                     if not name.startswith("ValueMapper") and d.get(s, name))
        mine = round(d.get(s, GENERATED)["bytes"])
        if mine > lowest:
            gaps.append(f"{SCENARIOS[s][0]} ({size(mine)} against {size(lowest)})")
    return (f"Memory: generated mapping allocates no more than the leanest other library in {len(measured) - len(gaps)} "
            f"of {len(measured)} scenarios" + ("; more in " + ", ".join(gaps) if gaps else "") + ".")


def history_counts(d):
    words = [change(old, new) for _, old, new in history_rows(d) if old]
    return (f"Against 1.2.7, the generated mapping is faster in {sum('faster' in w for w in words)} of "
            f"{len(words)} comparable scenarios, slower in {sum('slower' in w for w in words)} and not clearly "
            f"different in {sum(w == 'no clear change' for w in words)}.")


UNRELEASED = (f"\"1.4 preview\" is version {PREVIEW}: \"generated\" uses its source generator, \"runtime\" does not. "
              "1.3.0, the stable package, and 1.2.7 have no source generator.")


def summary(d):
    text = ["# Benchmark summary",
            "",
            "For readers who want the result without the statistics. The figures behind it are in the "
            "[technical report](technical.md).",
            "",
            "## What was measured",
            "",
            "How long one copy takes and how much memory it uses, for typical jobs, using ValueMapper, "
            "Mapperly, Mapster and AutoMapper, and code written by hand. Every library had to produce the same "
            f"result. Each measurement was repeated in {runs(d)} separate rounds on one computer. "
            "Shorter bars are better.",
            "",
            "ValueMapper can work in two ways: *generated*, where the mapping code is written while the "
            "application is built, and *runtime*, where it is prepared on first use. " + UNRELEASED,
            "",
            "Times are tiny: a nanosecond (ns) is a billionth of a second and a microsecond (µs) a millionth. "
            "The difference matters when an application copies very many objects.",
            "",
            "## The short answer",
            "",
            counts(d),
            "",
            memory_counts(d),
            "",
            history_counts(d),
            "",
            "Hand-written code is the reference. For lists of objects that contain further objects, ValueMapper "
            "takes much longer than the others because it keeps an object that appears twice in the source as "
            "one object in the copy; the other libraries and the hand-written code copy it twice.",
            "",
            "First-use figures time the first mapping call only. Generated code also registers itself when the "
            "application starts, which is not in them.",
            "",
            "## ValueMapper in each scenario",
            "",
            ranking_table(d),
            "Equivalent means the runs show a difference within 3%. A position is shared (joint) only then. "
            "Bulk figures for ValueMapper use several processor cores for large lists; the others use one.",
            "",
            "## Improvement over version 1.2.7",
            "",
            history_table(d, False),
            history_notes(),
            "![Time per operation, 1.2.7 and generated](history-time.svg)",
            "",
            "## Speed by scenario",
            "",
            "![Time per operation by library](competitive-time.svg)",
            "",
            "## Memory by scenario",
            "",
            "![Memory allocated per operation by library](competitive-memory.svg)",
            "",
            "## What these figures do not tell you",
            "",
            "Most rounds used short measurements to finish in hours rather than a day, so small differences "
            "are often not conclusive. "
            "They come from one computer and small example objects. Database and network work usually take "
            "thousands of times longer than copying an object. Measure your own application before choosing "
            "a library on speed alone."]
    (OUT / "summary.md").write_text("\n".join(text) + "\n", encoding="utf-8")


def technical(d):
    host = d.raw["host"]
    text = ["# Technical benchmark report", "",
            f"Source commit `{d.raw['commit']}`. " + UNRELEASED + " "
            f"Raw data: [dataset.json](dataset.json). Every table and chart "
            "in this documentation is generated from that file by `ValueMapper/Benchmark/report.py`.", "",
            "## Environment", "",
            table(["Item", "Value"], [[k, str(host.get(k))] for k in (
                "OsVersion", "ProcessorName", "PhysicalCoreCount", "LogicalCoreCount", "RuntimeVersion",
                "Architecture", "DotNetCliVersion", "BenchmarkDotNetVersion", "HasRyuJit", "Configuration")]),
            "Libraries: " + ", ".join(f"{k} {v}" for k, v in VERSIONS.items())
            + "; ValueMapper 1.2.7 and 1.3.0 from NuGet.", "",
            "## Method", "",
            f"- {runs(d)} rounds of each benchmark, alternating, with no other benchmark running; Release, memory "
            "diagnoser, pinned to the performance cores.",
            "- Round 1 of every suite but 1.3.0 used BenchmarkDotNet's default job; all else a shorter one (8 warm-up "
            "and 12 measured iterations of 250 ms). First-use benchmarks keep their own job in every round.",
            "- The stopping rule was fixed before measuring (`ValueMapper/Benchmark/adaptive.py`): three rounds, "
            "then up to five for every scenario not clearly different by more than 10%. The short job is less "
            "precise, so small differences often stay inconclusive.",
            "- First-use figures: one call in each of 15 fresh processes per run. Work done before the first "
            "call, such as a module initializer or loading the library, is not in them.",
            "- Outputs are checked against hand-written code before timing; a mapper must not share mutable "
            "objects with the source.",
            "- Figures below are the mean of the run means. The range is the lowest and highest run mean. A time "
            "position is shared only when the 90% confidence interval of the per-run ratio to its first library "
            "lies within 3% (`ValueMapper/Benchmark/stats.py`); memory positions when byte counts are equal.",
            "- Generated means the source generator with `Map` calls intercepted.", "",
            "## Reproduce", "",
            "```sh",
            "python ValueMapper/Benchmark/adaptive.py <dir>",
            "python ValueMapper/Benchmark/report.py collect <dir>",
            "python ValueMapper/Benchmark/report.py render",
            "```", "",
            "## Historical comparison", "",
            history_counts(d), "", history_table(d, True), history_notes(),
            "## Competitive results, ranked by time", "",
             counts(d), "", memory_counts(d), "",
             "Throughput is the inverse of time, so its ranking, highest first, is the same. The first-use "
             "scenarios are the cold-start ranking.", ""]
    for s in d.scenarios:
        title, description = SCENARIOS[s]
        text += [f"### {title}", "", f"Input: {description}.", ""]
        manual = d.get(s, "hand-written")
        rows = [[str(p), f"**{name}**" if name.startswith("ValueMapper") else name, time(r["mean"]),
                 f"{time(r['low'])} – {time(r['high'])}", f"{r['mean'] / manual['mean']:.2f}×",
                 size(r["bytes"]) if has_memory(s) else "–", rate(r["mean"])] for p, name, r in d.ranked(s)]
        rows.append(["ref", "hand-written", time(manual["mean"]), f"{time(manual['low'])} – {time(manual['high'])}",
                     "1.00×", size(manual["bytes"]) if has_memory(s) else "–", rate(manual["mean"])])
        for suite, label in (("libraries", "generated"), ("runtime", "runtime")):
            sequential = d.index.get((suite, s, SEQUENTIAL))
            if sequential:
                rows.append(["–", f"ValueMapper {label} `MapToExistingList` (one thread)", time(sequential["mean"]),
                             f"{time(sequential['low'])} – {time(sequential['high'])}",
                             f"{sequential['mean'] / manual['mean']:.2f}×", size(sequential["bytes"]),
                             rate(sequential["mean"])])
        text.append(table(["Rank", "Mapper", "Mean", "Range of runs", "vs hand-written", "Allocated", "Throughput"], rows))
        memory = ", ".join(f"{p}. {name} ({size(r['bytes'])})" for p, name, r in d.ranked(s, "bytes"))
        text += [f"Memory, lowest first: {memory}." if has_memory(s) else
                 "Memory is not reported: BenchmarkDotNet measures it on an already-warm call.", ""]
    text += ["## Every run", "",
             "Error is half of the 99.9% confidence interval. Gen0/1/2 are collections per 1,000 operations.", ""]
    rows = []
    for r in d.raw["results"]:
        for run in r["runs"]:
            rows.append([r["suite"], r["scenario"], r["method"], str(run["round"]),
                         time(run["mean"]), time(run["median"]), time(run["error"]), time(run["stddev"]),
                         str(run["n"]), size(run["bytes"]),
                         f"{run['gen0']:.3f} / {run['gen1']:.3f} / {run['gen2']:.3f}"])
    text.append(table(["Suite", "Scenario", "Method", "Run", "Mean", "Median", "Error", "StdDev", "N",
                       "Allocated", "Gen0/1/2"], rows))
    spread = sorted(((r["high"] / r["low"] - 1, r) for r in d.raw["results"]), key=lambda x: -x[0])[:8]
    drift = [d.index[("v127", s, "Manual")]["mean"] / d.get(s, "hand-written")["mean"]
             for s in d.scenarios if ("v127", s, "Manual") in d.index]
    text += ["## Variability", "",
             "Largest differences between runs: "
             + "; ".join(f"{r['suite']} {r['scenario']} {r['method']} {x * 100:.0f}%" for x, r in spread) + ".", "",
             f"The identical hand-written code measured {min(drift):.2f}× to {max(drift):.2f}× as long in the "
             f"1.2.7 suite as in the libraries suite (median {statistics.median(drift):.2f}×). Differences of that "
             "size between suites are noise.", "",
             "## Limitations", "",
             "- One machine, one runtime (.NET 8). No ARM, Linux or Native AOT measurements.",
             "- Small example models; no I/O.",
             "- ValueMapper `MapList` uses several threads for large lists, so its elapsed time is not its "
             "processor time.",
             "- First-use figures vary much more than warm figures."]
    (OUT / "technical.md").write_text("\n".join(text) + "\n", encoding="utf-8")
    (OUT / "index.md").write_text(
        "# Benchmarks\n\n- [Summary](summary.md): charts and positions in plain language\n"
        "- [Technical report](technical.md): method, every run and how to reproduce\n\n" + counts(d) + "\n\n"
        + history_counts(d) + "\n", encoding="utf-8")
    (OUT / "toc.yml").write_text("- name: Summary\n  href: summary.md\n- name: Technical report\n  href: technical.md\n",
                                 encoding="utf-8")


def runs(d):
    counts = [len(r["runs"]) for r in d.raw["results"]]
    return str(min(counts)) if min(counts) == max(counts) else f"{min(counts)} to {max(counts)}"


def readme(d):
    rows = []
    for s in [s for s in ("Flat", "Nested", "Order", "Bulk10000", "ColdFlat") if s in d.scenarios]:
        rows.append([SCENARIOS[s][0]] + [time(d.get(s, name)["mean"]) if d.get(s, name) else "–" for name in SUBJECTS]
                    + [time(d.get(s, "hand-written")["mean"])])
    block = "\n".join([UNRELEASED, "", counts(d), "", memory_counts(d), "", table(["Scenario"] + list(SUBJECTS) + ["Hand-written"], rows),
                       "### Compared with 1.2.7", "", history_counts(d), "", history_table(d, False),
                       history_notes()])
    path = ROOT / "README.md"
    text = path.read_text(encoding="utf-8")
    start, end = "<!-- perf:start -->", "<!-- perf:end -->"
    head, rest = text.split(start)
    path.write_text(head + start + "\n" + block + "\n" + end + rest.split(end)[1], encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:2] == ["collect"]:
        collect(sys.argv[2])
    elif sys.argv[1:2] == ["baseline"]:
        baseline(sys.argv[2])
    elif sys.argv[1:] == ["render"]:
        data = Data()
        charts(data)
        summary(data)
        technical(data)
        readme(data)
        print("rendered")
    else:
        raise SystemExit(__doc__)
