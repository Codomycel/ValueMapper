# ValueMapper — Known Issues

**Assessed commit**: `a0af6b4`

**Format rule**: `.automation/core/diagnostic_parser.py::parse_known_issues` turns every level-2
heading of the form `## Issue N — title` into an implementation task unless its
`**Status**:` line says fixed. Use that form (with `**Classification**`, `**Severity**`,
`**Status**` lines) only for work that should be queued. Once fixed, delete the section and
add a row under "Resolved".

**Queued issues: none.**

---

## Candidate defects (observed, not queued)

Reproduced against the assessed commit with a throwaway console probe; no tests or GitHub
issues were created for them. Check open issues before promoting one.

| Behaviour | Where in `ValueMapper.cs` |
|-----------|---------------------------|
| `List<A>` to `List<B>` with complex element types yields a list of nulls (`Convert.ChangeType` failure is swallowed) | `CopyListWithConvert`, `BuildChangeTypeConverter` |
| Array property with a different element type (`int[]` to `long[]`) is set to null (`TypeAs` yields null) | `CreateCollectionMapping`, array branch |
| `GetMappingReport` lists a write-only source property as mapped; `BuildMap` skips it | `GetMappingReport` (no `CanRead` filter) |
| `MapToArray` maps a null item to a default object; `MapList` throws `ArgumentNullException` | `MapToArray` (`MapToExistingList` has no null check either) |

The library also still emits nullable warnings (CS8600/8601/8603/8604/8625/8714). The bug
scan reads those from build output itself, so they are not listed as an issue here.

---

## Design limitations (intentional, do not queue)

- `TDestination : new()` is required; no constructor injection.
- Cycles are not detected. `MaxMappingDepth` (default 32) caps cross-type deep mapping only;
  same-type nested mapping (`MapComplexSameType`) has no depth guard.
- Cross-type nested objects are mapped through `PropertyInfo.GetValue` / `MethodInfo.Invoke`
  (`CreateDeepMapping`), slower than the compiled path.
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
| CI ignored test failures | `build.yml` propagates the `dotnet test` exit code |
| Non-atomic `StaticMapper.GetMap()` rebuild / lost `Clear` signal | Double-checked lock; `MarkCleared` takes the same lock |
| `ClearCaches()` did not rebuild delegates | Global cache-version counter |
| Dictionary properties reference-copied | `CopyDictionary` |
| AutoMapper vulnerability warnings in Benchmark | Dependency removed |
| Silent failures: `Nullable<T>`, Guid, TimeSpan, same-type nested, array sharing | Fixed with regression tests |
