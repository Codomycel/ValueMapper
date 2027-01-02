# ValueMapper benchmarks

BenchmarkDotNet comparison of ValueMapper with AutoMapper, Mapster, Mapperly and a hand-written baseline.
Run all commands from the repository root. Release configuration and a .NET 8 SDK are required.

```sh
# Equivalence check only (seconds)
dotnet run -c Release --project ValueMapper/Benchmark/Benchmark.csproj -- verify

# Smoke test: every benchmark runs, numbers are meaningless
dotnet run -c Release --project ValueMapper/Benchmark/Benchmark.csproj -- --filter "*Comparison*" --job Dry

# Full comparison measurement (about 45 minutes, quiet machine, on mains power)
dotnet run -c Release --project ValueMapper/Benchmark/Benchmark.csproj -- --filter "*Comparison*"

# ValueMapper-only benchmarks
dotnet run -c Release --project ValueMapper/Benchmark/Benchmark.csproj -- --filter "*ValueMapperBenchmarks*"
```

Running without arguments runs every benchmark. Reports are written to
`BenchmarkDotNet.Artifacts/results/` under the current directory.

## Scenarios

| Class | What is mapped |
|---|---|
| `FlatBenchmarks` | 7 same-typed properties |
| `NestedBenchmarks` | two levels of nested objects |
| `CollectionBenchmarks` | `List<string>`, `int[]`, `List<int>` to `List<long>` |
| `DictionaryBenchmarks` | two dictionaries of 50 entries |
| `ConversionBenchmarks` | nullables, `int` to `long`/`string`, `string` to `int`, `decimal` to `double`, enum and `Guid` to `string` |
| `BulkBenchmarks` | 100, 1,000 and 10,000 flat objects |
| `DeepBenchmarks` | five levels of nesting |
| `OrderBenchmarks` | scalars, a nested graph and a list of ten objects |
| `CustomBenchmarks` | two renamed and one ignored property |
| `NullableBenchmarks` | five nullable values copied to nullable values |
| `ArrayBenchmarks` | an array of 100 flat objects (`MapToArray`) |
| `ConcurrentBenchmarks` | flat mapping from every core at once |
| `ColdFlatBenchmarks`, `ColdNestedBenchmarks` | first mapping in a fresh process |

All classes except the `Cold*` ones measure the warm path. All report allocations.

## Equivalence

Before any benchmark runs, every mapper's output must match the manual baseline and must not
share a mutable object with the source. Mapperly is configured with `UseDeepCloning = true`
for this reason. A new scenario must be added to `Comparison/Equivalence.cs`.

## Comparison with ValueMapper 1.2.7

`ValueMapper/Benchmark.Historical` measures the published 1.2.7 package with the same data, class and
method names and job settings. It is a separate project because both assemblies are named
`ValueMapper`, and it is not part of the solution. Run it from its own directory:

```sh
cd ValueMapper/Benchmark.Historical
dotnet run -c Release -- verify      # which scenarios 1.2.7 gets right
dotnet run -c Release
```

## Paired runs and the equivalence rule

`run.py` builds and runs each variant once per round, alternating, so that ratios can be taken within
a round. Variants: the published `v127` and `v130` packages, the `runtime` engine, the generator
`registered`, `intercepted` or `disabled`, and `libraries` (every library, intercepted).

```sh
python ValueMapper/Benchmark/run.py <dir> --rounds 5 --variants v127 v130 runtime
python ValueMapper/Benchmark/report.py baseline <dir>   # documentation/benchmarks/baseline.json
```

`stats.py` decides "as fast as the fastest": the 90% confidence interval of the per-round ratio must
lie within 3% (equivalent) or wholly below 1 (faster). Overlapping ranges are not a tie. A claim at a
checkpoint needs five rounds. Check the rule with `python -m unittest discover -s ValueMapper/Benchmark`.

## Tiers

Use the cheapest tier that answers the question. Always name the classes a change can affect.
A routine cycle should take 30 minutes and no more than 60; only final validation may take longer (about 3 hours).

| Tier | When | Command (after `run.py <dir>`) |
|---|---|---|
| Smoke | Does it build and run | `--profile smoke --variants runtime --classes Flat` |
| Targeted | Is an experiment worth keeping | `--variants runtime --classes Order --base <checkout> --reject-below 0.05` (full job, three classes at most) |
| Regression | Before merging a change to a mapping path | `--variants runtime intercepted --classes ... --base <checkout>` (full job) |
| Checkpoint (25, 50, 75%) | Light regression check; no claims | `--profile quick --rounds 3` on the classes the merged work touched, with `--base` |
| Full (100%, release) | Any published figure or claim | `adaptive.py <dir> --affinity <mask>`: all variants and classes |

`adaptive.py` calls `run.py` round by round with the `quick` profile. Every class gets three rounds;
rounds four and five repeat only classes where generated mapping is not clearly (more than 10%) apart
from the fastest other library or from 1.2.7. The rule is fixed in the script, so do not change it
after seeing results. The short job finds fewer small differences than `full`: report those as
inconclusive, and re-measure a class with `run.py --profile full` if a decision depends on it.

`<checkout>` is a clean worktree of the commit to compare against, normally the merge base:
`git worktree add --detach <checkout> origin/main`. Only it and the candidate are measured, so the
published releases are not re-measured for every experiment. `python ValueMapper/Benchmark/compare.py <dir>`
prints the per-round ratios.

`--reject-below 0.05` stops after three or more rounds when no selected benchmark can still be 5%
faster. Looking after each round raises the chance of discarding a real gain, which is why it only
ever rejects. There is no early stop for success.

The `quick` profile is for **screening only**. Measured on the reference laptop (hybrid-core CPU,
on mains power, high-performance plan), with the same code on both sides, five rounds:

| Job | 90% interval of the ratio | Time |
|---|---|---|
| `quick` | about ±10 to ±40% | 19 min for 20 runs of 3 classes |
| `quick --affinity <performance cores>` | about ±6 to ±19% | 9 min for 10 runs of 2 classes |
| `full` (paired releases, not the same code) | about ±4% | about 14 min per variant over all classes |

It reproduces a large known difference (1.2.7 against 1.3.0: 8.2 and 6.1 times, against 7.9 and 6.1
with `full`), but it called identical code "slower" in one of four cases in each trial. Treat only
differences above about 25% as real, and use `full` on the affected classes for anything smaller.
Cold benchmarks keep their own job in every profile.

## Mapster build-time generation

`MapsterGenerated` measures the mapper that Mapster.Tool writes from `Comparison/MapsterGenerated.cs`.
The output is committed; regenerate it after changing the interface or the models:

```sh
dotnet tool restore
dotnet build ValueMapper/Benchmark -c Release
cd ValueMapper/Benchmark
DOTNET_ROLL_FORWARD=Major dotnet mapster mapper -a bin/Release/net8.0/Benchmark.dll -n Benchmark.Comparison.Generated -o Comparison/Generated
```

## Regression gates (SG-616)

| Gate | How | Blocks a merge |
|---|---|---|
| Allocations of warm `Map`, `MapList`, `MapToArray`, both engines | `AllocationTests` in the test run | yes |
| Generator work after an edit | generator tests | yes |
| Runtime-only throughput and cold start against 1.3.0 | `run.py <dir> --variants v130 runtime --classes Flat Nested ColdFlat`, then `compare.py` or `stats.py` | no |
| API dispatch: an unregistered pair, interception on against off | `run.py <dir> --variants runtime disabled --classes Unseen ColdUnseen` | no |

The `Flat` row of the 1.3.0 gate also covers the cost of a warm call through the public API.

Timings are never a blocking check: shared runners vary by more than the differences that matter.
Run the timing gates on a quiet machine before a release and for changes to a mapping path. A
result passes only as `faster` or `equivalent` (90% interval within 3%); `slower` or
`inconclusive`, including a 5-10% deficit to the fastest competitor, does not meet the target.

## Limitations

- **AutoMapper** is referenced by this project only. Version 15 and later is dual-licensed
  (commercial or reciprocal open source) and logs a warning when no license key is set.
  Never add it to `ValueMapperCore`.
- **Bulk:** `ValueMapper.MapList` is multi-threaded for 200 or more items (1,500 for a hot flat pair
  that runs no user code), and its elapsed time is then not comparable CPU cost. Compare `ValueMapper_Sequential` with the other single-threaded rows.
  `MemoryDiagnoser` reports allocations from all threads.
- **Two tiers:** warm ValueMapper figures measure the second compiled method where the pair is
  eligible (after 32 uses); cold figures measure the first.
- **Not covered:** collections of objects with the same element type, because ValueMapper
  shares the element instances.
- Cold-start results have a much higher variance than warm results.
