# ValueMapper — Module Map

**Assessed commit**: `5a0a3d4bc59bf813c5051f13cd1a96f6d1b0f560`

---

## Source Files

| File | Responsibility |
|------|---------------|
| `ValueMapper/ValueMapperCore/ValueMapper.cs` | All mapping logic: `BuildMap`, expression compilation, `InvokeMapping`, converters, collection handling, deep-object mapping, all public API methods |
| `ValueMapper/ValueMapperCore/Attribute/ValueMapperMappingAttribute.cs` | `[ValueMapperMapping(string sourcePropertyName)]` — property rename attribute |
| `ValueMapper/ValueMapperCore/Attribute/ValueMapperIgnoreAttribute.cs` | `[ValueMapperIgnore]` — property suppression marker |
| `ValueMapper/ValueMapper.sln` | Solution file; references ValueMapperCore, UnitTestXUnitNet6, Benchmark |

## Test Files

| File | Responsibility |
|------|---------------|
| `ValueMapper/UnitTestXUnitNet6/UnitTests.cs` | 25 `[Fact]` tests — primary regression suite (verified count) |
| `ValueMapper/UnitTestXUnitNet6/Source.cs` | Basic flat source model with `[ValueMapperMapping]` on source property |
| `ValueMapper/UnitTestXUnitNet6/Destination.cs` | Corresponding flat destination model |
| `ValueMapper/UnitTestXUnitNet6/SourceWithIgnoredProperties.cs` | Source model with `[ValueMapperIgnore]` |
| `ValueMapper/UnitTestXUnitNet6/DestinationWithIgnoredProperties.cs` | Destination model with `[ValueMapperIgnore]` |
| `ValueMapper/UnitTestXUnitNet6/TestModels.cs` | Extended models: enums, numeric conversion, nullable, deep object graphs (3 levels), complex/nested collection variants |

## Benchmark Files

| File | Responsibility |
|------|---------------|
| `ValueMapper/Benchmark/MapperComparisonBenchmarks.cs` | ValueMapper vs AutoMapper vs Mapster vs manual mapper — single object + 100k collection + warmup cost |
| `ValueMapper/Benchmark/ValueMapperBenchmarks.cs` | ValueMapper micro-benchmarks: cold start, simple/complex object, collections (100/1000/10000 items), type-conversion, custom-name mapping |
| `ValueMapper/Benchmark/Models.cs` | Benchmark-specific source/destination models |

## CI/CD Files

| File | Responsibility |
|------|---------------|
| `.github/workflows/build.yml` | Build + test on push/PR to `main`; ⚠️ test failures are non-fatal (see known-issues.md) |
| `.github/workflows/release.yml` | Pack + publish to NuGet.org on `v*` tag push; uses `secrets.NUGET_API_KEY` |

---

## Test Coverage Index

| Feature | Test method(s) in `UnitTests.cs` |
|---------|----------------------------------|
| Flat property mapping | `Map_BasicProperties_ShouldMapCorrectly` |
| Null source guard | `Map_NullSource_ShouldThrowArgumentNullException` |
| Runtime ignored properties | `Map_WithIgnoredProperties_ShouldNotMapIgnoredProperties` |
| String → enum (valid) | `Map_EnumMapping_ShouldMapStringToEnum` |
| String → enum (invalid, throws) | `Map_EnumMapping_ShouldHandleInvalidEnumValue` |
| String → enum (case-insensitive) | `Map_EnumMapping_ShouldBeCaseInsensitive` |
| `[ValueMapperMapping]` attribute | `Map_CustomMappedProperty_ShouldMapUsingAttribute` |
| `MapList` basic | `MapList_BasicList_ShouldMapAllItems` |
| `MapList` null | `MapList_NullList_ShouldThrowArgumentNullException` |
| `MapList` empty | `MapList_EmptyList_ShouldReturnEmptyList` |
| `MapList` with ignored | `MapList_WithIgnoredProperties_ShouldRespectIgnoredProperties` |
| `ClearCaches` | `ClearCaches_ShouldClearAllCaches` |
| Parallel path (1000 items) | `Map_LargeNumberOfObjects_ShouldUseParallelism` |
| Cross-type numeric conversion | `Map_DifferentTypes_ShouldConvertBetweenTypes` |
| Nullable destination | `Map_WithNullableDestination_ShouldHandleNulls` |
| Non-nullable destination (skip null) | `Map_WithNonNullableDestination_ShouldSkipNulls` |
| Cache reuse | `Map_CacheShouldWork_WhenCalledMultipleTimes` |
| `List<string>` mapping | `Map_ListStringProperties_ShouldMapCorrectly` |
| Deep object mapping (3 levels) | `Map_DeepObjectMapping_ShouldMapCorrectly` |
| Deep mapping with collections | `Map_DeepObjectMappingWithCollections_ShouldMapCollectionsCorrectly` |
| Deep mapping, null collections | `Map_DeepObjectMappingWithNullCollections_ShouldHandleNullsCorrectly` |
| Deep mapping, empty collections | `Map_DeepObjectMappingWithEmptyCollections_ShouldHandleEmptyCollectionsCorrectly` |
| Deep mapping, complex collections | `Map_DeepObjectMappingWithComplexCollections_ShouldMapComplexCollectionsCorrectly` |
| Deep mapping, nested collections | `Map_DeepObjectMappingWithNestedCollections_ShouldMapNestedCollectionsCorrectly` |
| Collection behaviour documentation | `Map_CollectionMappingBehavior_ShouldBeAccurate` |

---

## High-Risk Components

| Component | Location | Risk |
|-----------|----------|------|
| `StaticMapper<,>.GetMap()` | `ValueMapper.cs:41-51` | Non-atomic volatile-flag check+rebuild (see known-issues.md) |
| `CreateDeepMapping` | `ValueMapper.cs:909-970` | Falls back to `MethodInfo.Invoke`; loses compiled-expression perf |
| `build.yml` test step | `.github/workflows/build.yml:34-36` | Test failures silently swallowed; CI always green |
| `[ValueMapperMapping]` on source | `ValueMapper.cs:244-247` | `SourcePropertyName` names *destination* — counter-intuitive semantics |
