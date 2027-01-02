---
name: testing-benchmarking
description: Use when writing or running ValueMapper xUnit tests, the automation pytest suite, or performance benchmarks.
---

# Testing and benchmarking

## Library tests

```sh
dotnet test ValueMapper/ValueMapper.sln --configuration Release
dotnet test ValueMapper/ValueMapper.sln -c Release --filter "FullyQualifiedName~MapToArray"
```

- Add tests to `ValueMapper/UnitTestXUnitNet6/UnitTests.cs`, named `Api_Condition_Result`.
- `ClearCaches`, `Clear` and `MaxMappingDepth` are process-global; restore `MaxMappingDepth`.
- Do not weaken existing assertions to make a change pass.
- Existing nullable and xUnit2013 warnings are pre-existing; add none.
- The tests target net6.0. Also run them on the newest runtime (`DOTNET_ROLL_FORWARD=LatestMajor`):
  expression lookups can resolve differently there (`Enum.GetName` has private overloads).
- A failed second-tier compilation falls back silently. `MapRepeatedly` asserts that the pair was
  compiled; pass `compiles: false` only for pairs that are ineligible by design.

The solution includes the generator projects. Tests that read `GeneratedMapping<,>` fields must
first invoke the internal `RunDeferred`, because registration is deferred. Packaging changes:
`python tools/verify_package.py`.

Gates in the test run: `AllocationTests` (allocated bytes of warm calls, both engines) and
`BuildCostTests` (generator time budget, regeneration after an edit, assembly growth). Timing gates
are run by hand: see "Regression gates" in `ValueMapper/Benchmark/README.md`.

## Automation tests

`python -m pytest .automation/tests -q` (run from the repository root).

## Benchmarks

BenchmarkDotNet builds the `Benchmark.csproj` it finds from the **current directory**, not the one
given to `--project`. To measure a worktree, `cd` into it first; otherwise the "before" run silently
measures your working tree.

Release only; scenarios, commands and limitations are in `ValueMapper/Benchmark/README.md`.
`-- verify` checks that all mappers do equivalent work; `-- --filter "*Comparison*"` runs the
full comparison (about 45 minutes). Run nothing else CPU-heavy at the same time. Past numbers
are in `documentation/benchmarks/technical.md`.
For a performance claim, run the affected comparison classes before and after the change on the same
machine and report both. Never estimate numbers. Do not commit `BenchmarkDotNet.Artifacts`.

## Benchmark tiers

Use the cheapest tier: smoke, targeted (`run.py --base <checkout> --reject-below 0.05`, full job, few classes),
regression before merge, checkpoint, full. The table is in `ValueMapper/Benchmark/README.md`.
Name only affected classes. Routine cycles: 30 minutes, at most 60. Until all implementation is
merged, competitor gaps do not block a task; only regressions do. Early stop only rejects; claims need five `full` rounds. `quick` screens only
(differences under about 25% are noise; see the benchmark README). `python ValueMapper/Benchmark/compare.py <dir>` prints paired ratios.

## Generator benchmarks

`UseValueMapperGenerator=intercept` (environment variable) runs the comparison with the generated
engine; without it ValueMapper is the runtime engine.

Differences under about 10% need the old and new builds run alternately in several processes
(`--launchCount`); tables from different sessions mislead. Cold figures exclude library load and
module initializers; measure first use in a fresh process. A microbenchmark with concrete types
does not predict the library's shared generic code: confirm in the real benchmark.

## Publishing benchmark figures

- Three full runs each of `Benchmark` and `Benchmark.Historical` on an idle machine on mains power,
  alternating, then `report.py collect` and `render`. Never edit generated pages or numbers by hand.
- Run BenchmarkDotNet from the project directory; it finds the project from the current directory.
- After adding a scenario, confirm it appears in the results: an equivalence check alone does not
  create a benchmark (this happened for 1.3.0).
- First-use (cold) memory figures are meaningless in BenchmarkDotNet; do not report them.

The generator registers only pairs it sees at concrete call sites. A test that calls `Map` through a
generic helper passes without generating anything: call `Map` in the test and assert registration.
