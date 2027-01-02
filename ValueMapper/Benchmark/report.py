"""Builds every benchmark table and chart from one dataset.

    python report.py collect <runs-dir>   # BenchmarkDotNet JSON -> documentation/benchmarks/dataset.json
    python report.py render               # dataset.json -> reports, charts and the README summary
    python report.py baseline <runs-dir>  # run.py v127 and v130 runs -> documentation/benchmarks/baseline.json

<runs-dir> holds current-run1..N and v127-run1..N (--artifacts directories) and commit.txt.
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
LIBRARIES = ["ValueMapper", "AutoMapper", "Mapster", "Mapperly"]
VERSIONS = {"ValueMapper": "1.3.0", "AutoMapper": "17.0.0", "Mapster": "10.0.16", "Mapperly": "4.3.1"}
# Repository history was rewritten after these runs; the recorded hash is kept and the new one noted.
REHASHED = {"aad50d4": "(That commit is now `8004aab`: history was rewritten after the measurements.) "}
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
    "Graph10": "not measured on 1.2.7", "Graph100": "not measured on 1.2.7", "Graph1000": "not measured on 1.2.7",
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
    for suite in ("current", "v127"):
        runs = []
        for directory in sorted(runs_dir.glob(f"{suite}-run*")):
            if directory.is_dir():
                rows, host = read_run(directory)
                runs.append(rows)
                dataset["host"] = host
        if len(runs) < 3:
            raise SystemExit(f"{suite}: need 3 runs, found {len(runs)}")
        if any(run.keys() != runs[0].keys() for run in runs):
            raise SystemExit(f"{suite}: runs do not contain the same benchmarks")
        for scenario, method in sorted(runs[0]):
            each = [run[(scenario, method)] for run in runs]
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
        self.scenarios = [s for s in SCENARIOS if ("current", s, "Manual") in self.index]

    def get(self, scenario, library, suite="current"):
        method = PARALLEL if library == "ValueMapper" and scenario.startswith("Bulk") else library
        return self.index.get((suite, scenario, method))

    def ranked(self, scenario, field="mean"):
        """[(position, library, row)]; a position is shared only when equivalence with its first holder is shown (stats.py)."""
        rows = sorted(((lib, self.get(scenario, lib)) for lib in LIBRARIES), key=lambda x: x[1][field])
        result, leader = [], None
        for i, (lib, row) in enumerate(rows):
            if leader is not None:
                if field == "mean":
                    tied = verdict([r["mean"] for r in row["runs"]], [r["mean"] for r in leader["runs"]]) == "equivalent"
                else:
                    tied = round(row[field]) == round(leader[field])
            if leader is not None and tied:
                position = result[-1][0]
            else:
                position, leader = i + 1, row
            result.append((position, lib, row))
        return result

    def position(self, scenario, field="mean"):
        ranked = self.ranked(scenario, field)
        mine = next(p for p, lib, _ in ranked if lib == "ValueMapper")
        return mine, sum(p == mine for p, _, _ in ranked) > 1


def place(position, tied):
    name = {1: "1st", 2: "2nd", 3: "3rd", 4: "4th"}[position]
    return f"joint {name}" if tied else name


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
    left, right = 190, 110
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
    for name, field, fmt, keys in (
            ("competitive-time", "mean", time, d.scenarios),
            ("competitive-memory", "bytes", size, d.scenarios)):
        panels = []
        for s in keys:
            bars = [(lib, row[field], fmt(row[field]), lib == "ValueMapper") for _, lib, row in d.ranked(s, field)]
            if field == "bytes" and not has_memory(s):
                continue
            manual = d.index[("current", s, "Manual")]
            bars.append(("hand-written (reference)", manual[field], fmt(manual[field]), False))
            panels.append((SCENARIOS[s][0], bars))
        (OUT / f"{name}.svg").write_text(svg(panels), encoding="utf-8")
    panels = []
    for s in d.scenarios:
        old, new = d.get(s, "ValueMapper", "v127"), d.get(s, "ValueMapper")
        if old:
            star = " *" if s in V127_NOTES else ""
            panels.append((SCENARIOS[s][0] + star, [("1.2.7", old["mean"], time(old["mean"]), False),
                                                    ("1.3.0", new["mean"], time(new["mean"]), True)]))
    (OUT / "history-time.svg").write_text(
        svg(panels, legend=[("1.2.7", False), ("1.3.0", True)]), encoding="utf-8")


def history_rows(d):
    for s in d.scenarios:
        yield s, d.get(s, "ValueMapper", "v127"), d.get(s, "ValueMapper")


def change(old, new):
    """Plain wording for a time change."""
    means = [[r["mean"] for r in row["runs"]] for row in (new, old)]
    if verdict(*means) in ("equivalent", "inconclusive"):
        return "no clear change"
    ratio = old["mean"] / new["mean"]
    return f"{ratio:.1f}× faster" if ratio >= 1 else f"{1 / ratio:.1f}× slower"


def history_table(d, detailed):
    header = ["Scenario", "1.2.7", "1.3.0", "Change"]
    if detailed:
        header = ["Scenario", "1.2.7", "1.3.0", "Difference", "Time reduction", "Speed-up",
                  "Memory 1.2.7", "Memory 1.3.0", "Memory reduction", "Throughput 1.2.7", "Throughput 1.3.0"]
    rows = []
    for s, old, new in history_rows(d):
        title = SCENARIOS[s][0] + (" *" if s in V127_NOTES else "")
        if not old:
            missing = ["not comparable", time(new["mean"]), "newly correct"]
            if detailed:
                missing = ["not comparable", time(new["mean"]), "–", "–", "–", "–", size(new["bytes"]), "–", "–", rate(new["mean"])]
            rows.append([title] + missing)
        elif detailed:
            rows.append([title, time(old["mean"]), time(new["mean"]),
                         ("−" if new["mean"] < old["mean"] else "+") + time(abs(old["mean"] - new["mean"])),
                         f"{(1 - new['mean'] / old['mean']) * 100:.0f}%", f"{old['mean'] / new['mean']:.2f}×",
                         size(old["bytes"]) if has_memory(s) else "–", size(new["bytes"]) if has_memory(s) else "–",
                         f"{(1 - new['bytes'] / old['bytes']) * 100:.0f}%" if old["bytes"] and has_memory(s) else "–",
                         rate(old["mean"]), rate(new["mean"])])
        else:
            rows.append([title, time(old["mean"]), time(new["mean"]), change(old, new)])
    return table(header, rows)


def history_notes():
    lines = [f"- {SCENARIOS[k][0]}: {v}." for k, v in V127_MISSING.items()]
    lines += [f"- {SCENARIOS[k][0]} (*): {v}." for k, v in V127_NOTES.items()]
    return "\n".join(lines) + "\n"


def ranking_table(d):
    rows = []
    for s in d.scenarios:
        ranked = d.ranked(s)
        mine = d.get(s, "ValueMapper")
        winners = [lib for p, lib, _ in ranked if p == 1]
        best = ranked[0][2]
        ratio = mine["mean"] / best["mean"]
        # "Fastest" only when the runs show it against the next one
        other = ranked[1][2] if ranked[0][1] == "ValueMapper" else best
        outcome = verdict([r["mean"] for r in mine["runs"]], [r["mean"] for r in other["runs"]])
        longer = f"{ratio:.0f}× as long" if ratio >= 2 else f"{(ratio - 1) * 100:.0f}% longer"
        gap = ("equivalent" if outcome == "equivalent" else
               "fastest" if outcome == "faster" else
               "lowest mean, not conclusive" if ranked[0][1] == "ValueMapper" else
               f"{longer}, not conclusive" if outcome == "inconclusive" else longer)
        rows.append([SCENARIOS[s][0], " / ".join(winners), place(*d.position(s)), gap,
                     place(*d.position(s, "bytes")) if has_memory(s) else "not measured"])
    return table(["Scenario", "Fastest library", "ValueMapper speed", "Gap to fastest", "ValueMapper memory"], rows)


def counts(d):
    positions = [d.position(s) for s in d.scenarios]
    first = sum(p == 1 and not tied for p, tied in positions)
    joint = sum(p == 1 and tied for p, tied in positions)
    return (f"ValueMapper is the fastest of the four libraries in {first} of {len(positions)} scenarios and "
            f"joint fastest in {joint}. It is second in {sum(p == 2 for p, _ in positions)}, third in "
            f"{sum(p == 3 for p, _ in positions)} and fourth in {sum(p == 4 for p, _ in positions)}.")


def history_counts(d):
    words = [change(old, new) for _, old, new in history_rows(d) if old]
    return (f"Against 1.2.7, 1.3.0 is faster in {sum('faster' in w for w in words)} of {len(words)} comparable "
            f"scenarios, slower in {sum('slower' in w for w in words)} and unchanged in "
            f"{sum(w == 'no clear change' for w in words)}.")


def summary(d):
    text = ["# Benchmark summary",
            "",
            "For readers who want the result without the statistics. The figures behind it are in the "
            "[technical report](technical.md).",
            "",
            "## What was measured",
            "",
            "How long one copy takes and how much memory it uses, for typical jobs, using four libraries "
            "and code written by hand. Every library had to produce the same result. Each measurement was "
            "repeated in three separate full runs on one computer. Shorter bars are better.",
            "",
            "Times are tiny: a nanosecond (ns) is a billionth of a second and a microsecond (µs) a millionth. "
            "The difference matters when an application copies very many objects.",
            "",
            "## The short answer",
            "",
            counts(d),
            "",
            history_counts(d),
            "",
            "Hand-written code is the reference and is usually the quickest. Mapperly writes its code while "
            "the application is built, so it starts instantly; the other libraries, ValueMapper included, "
            "prepare on first use.",
            "",
            "## ValueMapper's place in each scenario",
            "",
            ranking_table(d),
            "A position is shared (joint) only when the runs show the library is within 3% of the leader of that position. Bulk figures for "
            "ValueMapper use several processor cores for large lists; the others use one.",
            "",
            "## Improvement over version 1.2.7",
            "",
            history_table(d, False),
            history_notes(),
            "![Time per operation, 1.2.7 and 1.3.0](history-time.svg)",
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
            "They come from one computer and small example objects. Database and network work usually take "
            "thousands of times longer than copying an object. Measure your own application before choosing "
            "a library on speed alone."]
    (OUT / "summary.md").write_text("\n".join(text) + "\n", encoding="utf-8")


def technical(d):
    host = d.raw["host"]
    text = ["# Technical benchmark report", "",
            f"Source commit `{d.raw['commit']}`. {REHASHED.get(d.raw['commit'][:7], '')}"
            f"Raw data: [dataset.json](dataset.json). Every table and chart "
            "in this documentation is generated from that file by `ValueMapper/Benchmark/report.py`.", "",
            "## Environment", "",
            table(["Item", "Value"], [[k, str(host.get(k))] for k in (
                "OsVersion", "ProcessorName", "PhysicalCoreCount", "LogicalCoreCount", "RuntimeVersion",
                "Architecture", "DotNetCliVersion", "BenchmarkDotNetVersion", "HasRyuJit", "Configuration")]),
            "Libraries: " + ", ".join(f"{k} {v}" for k, v in VERSIONS.items()) + "; ValueMapper 1.2.7 from NuGet.", "",
            "## Method", "",
            "- Three full runs of each suite, alternating, with no other benchmark running; BenchmarkDotNet "
            "default jobs, Release, memory diagnoser.",
            "- First-use figures: one call in each of 15 fresh processes per run.",
            "- Outputs are checked against hand-written code before timing; a mapper must not share mutable "
            "objects with the source.",
            "- Figures below are the mean of the three run means. The range is the lowest and highest run "
            "mean. A time position is shared only when the 90% confidence interval of the per-run ratio to its first library "
            "lies within 3% (`ValueMapper/Benchmark/stats.py`); memory positions when byte counts are equal.",
            "- 1.2.7 is measured by `ValueMapper/Benchmark.Historical` with the same data and job settings.", "",
            "## Reproduce", "",
            "```sh",
            "cd ValueMapper/Benchmark",
            'dotnet run -c Release -- --filter "Benchmark.Comparison*" --exporters json github --artifacts <dir>/current-run1',
            "cd ../Benchmark.Historical",
            'dotnet run -c Release -- --filter "*" --exporters json github --artifacts <dir>/v127-run1',
            "# repeat for run2 and run3, write the commit SHA to <dir>/commit.txt, then",
            "python ../Benchmark/report.py collect <dir> && python ../Benchmark/report.py render",
            "```", "",
            "## Historical comparison: 1.2.7 and 1.3.0", "",
            history_counts(d), "", history_table(d, True), history_notes(),
            "## Competitive results, ranked by time", ""]
    for s in d.scenarios:
        title, description = SCENARIOS[s]
        text += [f"### {title}", "", f"Input: {description}.", ""]
        manual = d.index[("current", s, "Manual")]
        rows = [[str(p), f"**{lib}**" if lib == "ValueMapper" else lib, time(r["mean"]),
                 f"{time(r['low'])} – {time(r['high'])}", f"{r['mean'] / manual['mean']:.2f}×",
                 size(r["bytes"]) if has_memory(s) else "–", rate(r["mean"])] for p, lib, r in d.ranked(s)]
        rows.append(["ref", "hand-written", time(manual["mean"]), f"{time(manual['low'])} – {time(manual['high'])}",
                     "1.00×", size(manual["bytes"]) if has_memory(s) else "–", rate(manual["mean"])])
        sequential = d.index.get(("current", s, SEQUENTIAL))
        if sequential:
            rows.append(["–", "ValueMapper `MapToExistingList` (one thread)", time(sequential["mean"]),
                         f"{time(sequential['low'])} – {time(sequential['high'])}",
                         f"{sequential['mean'] / manual['mean']:.2f}×", size(sequential["bytes"]), rate(sequential["mean"])])
        text.append(table(["Rank", "Mapper", "Mean", "Range of runs", "vs hand-written", "Allocated", "Throughput"], rows))
        memory = ", ".join(f"{p}. {lib} ({size(r['bytes'])})" for p, lib, r in d.ranked(s, "bytes"))
        text += [f"Memory, lowest first: {memory}." if has_memory(s) else
                 "Memory is not reported: BenchmarkDotNet measures it on an already-warm call.", ""]
    text += ["## Every run", "",
             "Error is half of the 99.9% confidence interval. Gen0/1/2 are collections per 1,000 operations.", ""]
    rows = []
    for r in d.raw["results"]:
        for i, run in enumerate(r["runs"], 1):
            rows.append(["1.3.0" if r["suite"] == "current" else "1.2.7", r["scenario"], r["method"], str(i),
                         time(run["mean"]), time(run["median"]), time(run["error"]), time(run["stddev"]),
                         str(run["n"]), size(run["bytes"]),
                         f"{run['gen0']:.3f} / {run['gen1']:.3f} / {run['gen2']:.3f}"])
    text.append(table(["Suite", "Scenario", "Method", "Run", "Mean", "Median", "Error", "StdDev", "N",
                       "Allocated", "Gen0/1/2"], rows))
    spread = sorted(((r["high"] / r["low"] - 1, r) for r in d.raw["results"]), key=lambda x: -x[0])[:8]
    drift = [d.index[("v127", s, "Manual")]["mean"] / d.index[("current", s, "Manual")]["mean"]
             for s in d.scenarios if ("v127", s, "Manual") in d.index]
    text += ["## Variability", "",
             "Largest differences between runs: "
             + "; ".join(f"{r['scenario']} {r['method']} {x * 100:.0f}%" for x, r in spread) + ".", "",
             f"The identical hand-written code measured {min(drift):.2f}× to {max(drift):.2f}× as long in the "
             "1.2.7 suite as in the 1.3.0 suite (median "
             f"{statistics.median(drift):.2f}×). Differences of that size between suites are noise.", "",
             "## Limitations", "",
             "- The nullable and array benchmarks of 1.3.0 were added after the main runs and measured separately, "
             "three times, with the same library source.",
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


def readme(d):
    rows = []
    for s in ("Flat", "Nested", "Order", "Bulk10000", "ColdFlat"):
        rows.append([SCENARIOS[s][0]] + [time(d.get(s, lib)["mean"]) for lib in LIBRARIES]
                    + [time(d.index[("current", s, "Manual")]["mean"]), place(*d.position(s))])
    block = "\n".join([counts(d), "",
                       table(["Scenario"] + LIBRARIES + ["Hand-written", "ValueMapper rank"], rows),
                       "### 1.3.0 compared with 1.2.7", "", history_counts(d), "", history_table(d, False),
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
