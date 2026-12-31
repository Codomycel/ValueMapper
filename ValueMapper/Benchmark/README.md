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
