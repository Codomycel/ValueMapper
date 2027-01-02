# ValueMapper — Known Issues

**Assessed commit**: `a8d9f39`

**Format rule**: `.automation/core/diagnostic_parser.py::parse_known_issues` turns every level-2
heading of the form `## Issue N — title` into an implementation task unless its
`**Status**:` line says fixed. Use that form (with `**Classification**`, `**Severity**`,
`**Status**` lines) only for work that should be queued. Once fixed, delete the section and
add a row under "Resolved".

**Queued issues: none.**

---

## Candidate defects (observed, not queued)

Reproduced again against `f8d7e4a` with a throwaway console probe; no tests exist for them.
The enum row is issue #115; the rest are deferred draft items in roadmap phase P12 on the
project board. Check open issues before promoting one.

| Behaviour | Where in `ValueMapper.cs` |
|-----------|---------------------------|
| An enum mapped to a different enum type gives the zero value | `BuildConverter` falls through to `Convert.ChangeType` |
| A struct destination is returned unpopulated although `new()` allows it | setters receive the struct by value |
| `MapToExistingList` appends a default object for a null item; `MapList` and `MapToArray` reject it | `MapToExistingList` |
| A reference destination that is not a string, `object`, collection or mappable class (`Uri`, interfaces, no parameterless constructor) is never assigned (`Version` arrives as `0.0`), yet the report lists it as mapped | `BuildAssignment` |
| Narrowing dictionary keys out of range become 0 instead of nulling the dictionary | `CopyDictionaryWithConvert` |
| A source with several `IEnumerable<T>` interfaces uses the first, not the matching one | `GetSourceElementType` |
| A dictionary subclass mapped to an unrelated list yields `[null]` | `GetSourceElementType` |
| Identical types: `Map` and `MapList` return the source instances, `MapToArray` and `MapToExistingList` copy them (documented on the limitations page) | the same-type fast paths |
| Two readable source properties differing only by case, or one hidden with `new` under another type, make the pair throw `TypeInitializationException` permanently | `BuildMap` (`ToDictionary`) |
| Properties an interface source type inherits from another interface are not mapped | `GetTypeProperties` |
| A null `afterMap` is ignored by `Map` but throws in `MapList` | `Map`, `MapList` |

The XML doc of `ValueMapperMappingAttribute` says it has no effect on source properties, but
`BuildMap` honours it there. The library also still emits nullable warnings (CS86xx/CS8714);
the bug scan records them only if `include_nullable_warnings` is enabled.

---

## Source generator (epic #166, unreleased)

Open performance gaps (final run at 32a11e8, generated mapping against the fastest other library;
`documentation/benchmarks/` has the figures, #172 tracks the target):

- Lists whose elements have nested members, in 1.3.0 too: 7.6-13x Mapster build-time (#333).
- Order with ten lines 1.65x, 100-object list 1.18x, array 1.12x, first use of a nested object 1.18x,
  conversions 1.09x, 1,000-object list 1.08x, collections 1.06x. Others are faster, equivalent or
  inconclusive.

Not defects: these are left to the runtime engine, which maps them as before.

- Conversions from nullable sources, and text to enum, `Guid` or `TimeSpan`.
- Lists inside nested objects, list elements holding objects or collections, other collection types.
- Cyclic type graphs.

Performance: keeping shared objects shared in generated object lists costs about 17-45 ns per
10-element order, so libraries without that behaviour are faster there (#224).

---

## Design limitations (intentional, do not queue)

- `TDestination : new()` is required; no constructor injection.
- Cycles are not detected. `MaxMappingDepth` (default 32) caps cross-type deep mapping only;
  same-type nested mapping (`MapComplexSameType`) has no depth guard.
- Second tier only: a nested destination constructor that maps a collection does not see the outer
  root on the cycle path, and a root constructor lowering `MaxMappingDepth` applies one call later.
- Second tier, object lists (#140): an element constructor that maps the same root object again gets
  destination instances separate from the outer call, and one that lowers `MaxMappingDepth` does not
  affect nested objects mapped after the list in that call.
- `List<T>`, array and `Dictionary` copies are new containers with shallow elements. Other
  collection types are reference-copied.
- Most conversion and nested-mapping errors are swallowed and leave a default value;
  invalid string-to-enum throws `ArgumentException`.
- `[ValueMapperMapping]` on a source property names the **destination** property. Prefer
  placing it on the destination.

---

## Resolved (do not re-implement)

| Topic | Resolution |
|-------|------------|
| Stale and wrong README statements, root and package | Rewritten for 1.3.0 |
| 1.2.7 left nullable and same-enum-type properties unset | Correct since 1.2.9/1.3.0; listed in the upgrade guide |
| Collection elements lost when element types differ | #110 |
| CI ignored test failures | `build.yml` propagates the `dotnet test` exit code |
| Non-atomic `StaticMapper.GetMap()` rebuild / lost `Clear` signal | Double-checked lock; `MarkCleared` takes the same lock |
| `ClearCaches()` did not rebuild delegates | Global cache-version counter |
| Dictionary properties reference-copied | `CopyDictionary` |
| AutoMapper vulnerability warnings in Benchmark | Removed, then re-added to the benchmark project only at 17.0.0 (#118) |
| Silent failures: `Nullable<T>`, Guid, TimeSpan, same-type nested, array sharing | Fixed with regression tests |
| `Nullable<T>` source to non-nullable destination not mapped | #111: value converted; null leaves the destination's initial value |
| `GetMappingReport` listed write-only sources as mapped | #112: `CanRead` filter |
| `MapToArray` mapped null items to default objects | #112: throws like `MapList`; keeps nulls for identical types with no ignore set |
| Automation spent quota on already-resolved tasks | #113: staleness check before quota; empty diffs parked |
| Automation GitHub identity not isolated | #113: isolated gh profile, login and remote verified before writes |
| Stop Today ignored by the controller | #113: controller honours the flag |

## Trimming and Native AOT (not supported, SG-707)

The runtime engine uses reflection and publishing reports IL2104. `tools/verify_package.py` runs a
trimmed sample (and a native AOT one off Windows). Trimming removes constructor parameter names, so
`Create` then works only where construction was generated. Under native AOT `MapList` also throws
`PlatformNotSupportedException`.
