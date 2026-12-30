# ValueMapper — Module Map

**Assessed commit**: `a8d9f39`

## Library

| File (under `ValueMapper/`) | Responsibility |
|------|----------------|
| `ValueMapperCore/ValueMapper.cs` | `StaticMapper<,>`, `Converter<,>`, public `ValueMapper` class, `MappingReport` |
| `ValueMapperCore/Attribute/*.cs` | `[ValueMapperMapping]`, `[ValueMapperIgnore]` |
| `ValueMapperCore/README.md` | NuGet package readme (update for public API changes) |

## Tests

| File (under `ValueMapper/UnitTestXUnitNet6/`) | Responsibility |
|------|----------------|
| `UnitTests.cs` | 105 test cases (`[Fact]` and `[Theory]`) (`ValueMapperTests`) plus test-local model classes at the end |
| `TestModels.cs`, `Source*.cs`, `Destination*.cs` | Shared models |

Test names are prefixed by the API or feature under test (`Map_`, `MapList_`, `MapToArray_`,
`TryMap_`, `MapToExisting_`, `GetMappingReport_`, `Clear`/`PreWarmMapping`); search by prefix.

## Benchmarks (`ValueMapper/Benchmark/`)

`ValueMapperBenchmarks.cs` (micro), `MapperComparisonBenchmarks.cs` (vs Mapster and manual
mappers), `Models.cs`, `Program.cs` (`quick` argument for a stopwatch run).

## CI and other

| File | Responsibility |
|------|----------------|
| `.github/workflows/build.yml` | Build and test on push/PR to `main` |
| `.github/workflows/validate-candidate.yml` | Build and test `automation/candidate/**` |
| `.github/workflows/release.yml` | Publish to NuGet on `v*` tags |
| `ValueMapper/.github/workflows/ci.yml` | Inert (GitHub ignores nested workflow folders) |
| `.automation/` | Automation pipeline, see its `README.md` |

## High-risk areas

`StaticMapper.GetMap`/`MarkCleared` (concurrency); `CreateDeepMapping` (finds `Map` by
reflection on name and parameter count); the per-property catch blocks built by `Guard` (hide errors).
