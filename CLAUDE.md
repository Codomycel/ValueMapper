# ValueMapper — Project Guide

## Project

Lightweight, zero-runtime-dependency .NET 6 object-to-object mapper.
NuGet package: `ValueMapper` v1.2.4 (MIT). Namespace: `ValueMapperUtility`.

## Technology stack

- Library: C# / net6.0, BCL only (no NuGet dependencies)
- Tests: xUnit 2.4.2, net6.0
- Benchmarks: BenchmarkDotNet 0.15.1, net8.0

## Build & test commands

```sh
dotnet restore ValueMapper/ValueMapper.sln
dotnet build  ValueMapper/ValueMapper.sln --configuration Release
dotnet test   ValueMapper/ValueMapper.sln --configuration Release
dotnet pack   ValueMapper/ValueMapperCore/ValueMapper.csproj --configuration Release
# Benchmarks (Release required):
dotnet run --project ValueMapper/Benchmark/Benchmark.csproj --configuration Release
```

## Architecture essentials

- `ValueMapper` (static class) — sole public API; 5 methods (see below).
- `StaticMapper<TSrc,TDst>` — per type-pair CLR-initialized cache holding one compiled
  `Action<TSrc, TDst, ISet<string>>` delegate.
- `Converter<TSrc,TDst>` — per conversion-pair immutable converter cache.
- Two `ConcurrentDictionary` caches for `PropertyInfo[]` and ignored-property sets.
- `MapList` uses `Parallel.For` for collections ≥ 200 items (max 8 threads).

## Public API

```csharp
T             Map<T>(T source)                                      // identity fast-path
TDst          Map<TSrc,TDst>(TSrc source, ISet<string>? ignored)   // single object
List<TDst>    MapList<TSrc,TDst>(IEnumerable<TSrc>, ISet<string>?) // collection
void          PreWarmMapping<TSrc,TDst>()
void          Clear<TSrc,TDst>()
void          ClearCaches()
```

## Attributes

```csharp
[ValueMapperMapping("sourcePropName")]  // on destination property — rename source
[ValueMapperIgnore]                     // on destination property — suppress mapping
```

## Coding conventions

- **Zero runtime dependencies** — do not add NuGet references to ValueMapperCore.
- **Backward compatibility** — do not change or remove existing public method signatures.
- **Thread safety** — mapping actions are stateless after build; cache rebuilds must remain
  safe under concurrent access.
- **Performance** — keep the compiled-expression path for primitive/flat mapping;
  do not replace it with reflection.
- **TDestination constraint** — always requires `new()` (parameterless constructor).
- **Regression tests** — every bug fix must include or update a test in
  `ValueMapper/UnitTestXUnitNet6/UnitTests.cs`.

## Knowledge files (load only when relevant)

- Architecture & execution flow: `.claude/knowledge/architecture.md`
- File responsibilities & test index: `.claude/knowledge/module-map.md`
- Known issues & limitations: `.claude/knowledge/known-issues.md`
- Automation pipeline (CLI, scheduling, monitoring, security): `.automation/README.md`
