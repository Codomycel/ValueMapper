# ValueMapper — Module Map

**Assessed commit**: `c0ea867`

## Library

| File (under `ValueMapper/`) | Responsibility |
|------|----------------|
| `ValueMapperCore/ValueMapper.cs` | `StaticMapper<,>`, `Converter<,>`, public `ValueMapper` class, `MappingReport` |
| `ValueMapperCore/DirectMapping.cs` | Second-tier compiled mapper for hot pairs (`BuildDirect`) |
| `ValueMapperCore/Attribute/*.cs` | `[ValueMapperMapping]`, `[ValueMapperIgnore]` |
| `ValueMapperCore/README.md` | NuGet package readme (update for public API changes) |

## Tests

| File (under `ValueMapper/UnitTestXUnitNet6/`) | Responsibility |
|------|----------------|
| `UnitTests.cs` | Test cases (`[Fact]` and `[Theory]`) (`ValueMapperTests`) plus test-local model classes at the end |
| `TestModels.cs`, `Source*.cs`, `Destination*.cs` | Shared models |

Test names are prefixed by the API or feature under test (`Map_`, `MapList_`, `MapToArray_`,
`TryMap_`, `MapToExisting_`, `GetMappingReport_`, `Clear`/`PreWarmMapping`); search by prefix.

## Benchmarks (`ValueMapper/Benchmark/`)

`Comparison/` (ValueMapper against AutoMapper, Mapster, Mapperly and manual code, with
equivalence checks), `ValueMapperBenchmarks.cs` (micro). Commands in its `README.md`,
latest numbers in `RESULTS.md`.

## CI and other

| File | Responsibility |
|------|----------------|
| `.github/workflows/build.yml` | Build and test on push/PR to `main` |
| `.github/workflows/validate-candidate.yml` | Build and test `automation/candidate/**` |
| `.github/workflows/release.yml` | Publish to NuGet on `v*` tags |
| `ValueMapper/.github/workflows/ci.yml` | Inert (GitHub ignores nested workflow folders) |
| `.automation/` | Automation pipeline, see its `README.md` |

## High-risk areas

`StaticMapper.GetMap`/`MarkCleared` (concurrency); `BuildAssignment` (decides what each property does); the per-property catch blocks built by `Guard` (hide errors).
