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

## Automation tests

`python -m pytest .automation/tests -q` (run from the repository root).

## Benchmarks

Release only; commands are in `CLAUDE.md`. Append `-- quick` for a rough stopwatch run. Other
arguments such as `--filter` are ignored by `Program.cs`, which then runs both suites.
For a performance claim, run `ValueMapperBenchmarks` before and after the change on the same
machine and report both. Never estimate numbers. Do not commit `BenchmarkDotNet.Artifacts`.
