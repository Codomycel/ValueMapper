# ValueMapper benchmarks

BenchmarkDotNet comparison of ValueMapper with Mapster, Mapperly and a hand-written baseline.
Run all commands from the repository root. Release configuration and a .NET 8 SDK are required.

```sh
# Equivalence check only (seconds)
dotnet run -c Release --project ValueMapper/Benchmark/Benchmark.csproj -- verify

# Smoke test: every benchmark runs, numbers are meaningless
dotnet run -c Release --project ValueMapper/Benchmark/Benchmark.csproj -- --filter "*Comparison*" --job Dry

# Full comparison measurement (about 20-30 minutes, quiet machine, on mains power)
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
| `BulkBenchmarks` | 10,000 flat objects |
| `ColdFlatBenchmarks`, `ColdNestedBenchmarks` | first mapping in a fresh process |

All classes except the `Cold*` ones measure the warm path. All report allocations.

## Equivalence

Before any benchmark runs, every mapper's output must match the manual baseline and must not
share a mutable object with the source. Mapperly is configured with `UseDeepCloning = true`
for this reason. A new scenario must be added to `Comparison/Equivalence.cs`.

## Limitations

- **AutoMapper is not included.** It was deliberately removed from this repository because of
  package vulnerability warnings.
- **Bulk:** `ValueMapper.MapList` is multi-threaded for 200 or more items, so its elapsed time is
  not comparable CPU cost. Compare `ValueMapper_Sequential` with the other single-threaded rows.
  `MemoryDiagnoser` reports allocations from all threads.
- **Not covered, because ValueMapper does not currently map them correctly:** lists, arrays or
  dictionaries whose element type is a different class in the destination, and `int?` to `int`.
- **Not covered, because ValueMapper copies shallowly:** collections of objects with the same
  element type share the element instances.
- Cold-start results have a much higher variance than warm results.
