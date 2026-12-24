# ValueMapper — Known Issues

**Assessed commit**: `5a0a3d4bc59bf813c5051f13cd1a96f6d1b0f560`

Issues are classified as: **Confirmed defect** | **Verified non-atomic operation** | **Design limitation**.

---

## Issue 1 — CI silently swallows test failures ✅ FIXED

**Classification**: Confirmed defect → **Resolved**
**Severity**: High
**Status**: Fixed in `.github/workflows/build.yml` (Phase 3)

**Original evidence** — `.github/workflows/build.yml:34-36` (pre-fix):
```yaml
shell: bash
run: |
  dotnet test ${{ env.SOLUTION_FILE }} --no-build --configuration Release || echo "::warning::Tests failed but we're continuing the workflow"
  exit 0
```

**Fix applied**: Replaced with a single-line step; `dotnet test` exit code now propagates directly:
```yaml
run: dotnet test ${{ env.SOLUTION_FILE }} --no-build --configuration Release
```
No `shell` override, no `continue-on-error`, no exit-code suppression.

**Baseline recorded** (commit `5a0a3d4bc59bf813c5051f13cd1a96f6d1b0f560`, Release build, local):
- Build: succeeded, 0 errors
- Tests: 25 total / **25 passed** / 0 failed
- Build warnings: 8 total (see Issue 6 and Issue 7 below)

---

## Issue 2 — Non-atomic cache invalidation in `StaticMapper.GetMap()`

**Classification**: Verified non-atomic operation — runtime impact requires further investigation and concurrency testing
**Severity**: Medium (potential under heavy concurrent clear+map; worst case is redundant recompilation, not data corruption)
**Status**: Verified in source; concurrency impact not stress-tested

**Evidence** — `ValueMapper/ValueMapperCore/ValueMapper.cs:41-51`:
```csharp
public static Action<TSource, TDestination, ISet<string>> GetMap()
{
    if (_isCleared)                               // read volatile flag
    {
        Map = ValueMapper.BuildMap<TSource, TDestination>(); // rebuild
        _isCleared = false;                       // clear flag
    }
    return Map;
}
```
The check-then-act sequence (read `_isCleared` → rebuild → assign `Map` → write `_isCleared`) is not atomic. Two threads can simultaneously observe `_isCleared == true`, both rebuild, and both assign `Map`. Because `BuildMap` is deterministic and stateless, the outcome is correct (the later write wins), but it wastes CPU on duplicate compilation. Under sustained concurrent `Clear` + `Map` calls on the same type pair, there is also a brief window where a thread may read a stale `Map` delegate between the reassignment and the flag clear.

**Suggested validation**:
- Write a stress test on an isolated branch: N threads alternating `Clear<TSrc,TDst>()` and `Map<TSrc,TDst>()` on the same pair; assert all results are correct and monitor for allocation spikes.
- Compare allocated bytes with and without concurrent clearing using `[MemoryDiagnoser]`.

**Fix direction (if pursued)**: Replace the volatile flag with a `Interlocked.CompareExchange` or a lightweight lock scoped to the rebuild. Do not change the public API.

---

## Issue 3 — Reflection invocation in deep object mapping

**Classification**: Design limitation (intentional fallback; not a correctness bug)
**Severity**: Low functional impact; measurable performance regression for deep object graphs
**Status**: Confirmed in source

**Evidence** — `ValueMapper/ValueMapperCore/ValueMapper.cs:939-953` (`CreateDeepMapping`):
```csharp
Func<TSource, object> getter = source =>
{
    var sourceValue = srcProp.GetValue(source);       // reflection read
    if (sourceValue == null) return null;
    return mapMethod.Invoke(null, new object[] { sourceValue, null }); // reflection call
};
```
When source and destination property types are both complex objects (class with properties, not primitive/enum/collection), `BuildMap` falls back to `MethodInfo.Invoke` rather than compiling a typed delegate. This bypasses the expression-compilation pipeline, adds allocation (boxing args array), and cannot be inlined.

**Suggested validation**: Run `ValueMapperBenchmarks.MapComplexObject` vs `MapSimpleObject` with `[MemoryDiagnoser]`; compare Gen0 allocations per op. For perf fixes, compare equivalent workloads before and after the change.

**Fix direction (if pursued)**: Build a typed `Func<TSrc, TDst>` delegate using `Expression.Call` on the generic `Map` method, cached per type pair. Requires careful handling of the recursive `BuildMap` to avoid stack overflow on circular types.

---

## Issue 4 — Dictionary properties are reference-copied

**Classification**: Design limitation (documented behaviour, test-verified)
**Severity**: Low — expected by callers who have read the documentation; unexpected for new callers
**Status**: Confirmed by test assertions

**Evidence** — `UnitTestXUnitNet6/UnitTests.cs:414` and `:654`:
```csharp
// Dictionary: ValueMapper copies the reference (same instance)
Assert.Same(source.Child.Metadata, destination.Child.Metadata);
```
`IsCollection` returns `true` for `Dictionary<,>` (implements `IEnumerable`). The collection-mapping path in `CreateCollectionMapping` only creates a new `List<T>` for `List<>` generics; all other collection types (including `Dictionary<,>`) copy the reference.

**Implication**: Mutating a dictionary after mapping mutates both source and destination. This is intentional and asserted by existing tests; it should not be changed without a test update and version consideration.

---

## Issue 5 — `[ValueMapperMapping]` attribute semantics are misleading on source properties

**Classification**: Design limitation
**Severity**: Nit — API confusion risk when writing new mappings
**Status**: Confirmed in source

**Evidence** — `ValueMapper/ValueMapperCore/ValueMapper.cs:244-247`:
```csharp
src = srcProps.Values.FirstOrDefault(sp =>
    sp.GetCustomAttribute<ValueMapperMappingAttribute>(true)?.SourcePropertyName
    .Equals(dst.Name, StringComparison.OrdinalIgnoreCase) == true);
```
When `[ValueMapperMapping]` is placed on a source property, the field `SourcePropertyName` is compared against the **destination** property name — not another source property. The field name implies it names a source, but in this code path it names a destination. The conventional and unambiguous usage is to place the attribute on the destination property.

**Suggested convention**: Always place `[ValueMapperMapping("sourcePropName")]` on the **destination** property. Avoid placing it on source properties to prevent confusion.

---

## Issue 6 — AutoMapper vulnerability warnings in Benchmark project (future investigation)

**Classification**: Design limitation (benchmark-only dependency)
**Severity**: Low for the library; medium for the benchmark project
**Status**: Observed during Phase 3 baseline build; not yet investigated

**Evidence** — 3 × `NU1903` warnings on restore and build, all scoped to `ValueMapper/Benchmark/Benchmark.csproj`:
```
AutoMapper 14.0.0 — GHSA-6vhm-j9h7-f9gh (high)
AutoMapper 14.0.0 — GHSA-gpwp-5797-mjff (high)
AutoMapper 14.0.0 — GHSA-rvv3-g6hj-g44x (high)
```
`ValueMapperCore` has zero runtime dependencies and is unaffected. The warnings appear because the benchmark project references AutoMapper solely to compare mapping performance.

**Suggested action**: Upgrade `AutoMapper` in `Benchmark.csproj` to a patched version, or add a `<NuGetAuditSuppress>` entry if the vulnerability does not apply in the benchmark context. Do not change `ValueMapperCore` dependencies.

---

## Issue 7 — Nullable reference type warnings in ValueMapper.cs (future investigation)

**Classification**: Pre-existing code quality issue
**Severity**: Low (warnings, not errors; no known runtime impact)
**Status**: Observed during Phase 3 baseline build; pre-existing, not introduced by Phase 3

**Evidence** — 5 × nullable warnings in `ValueMapper/ValueMapperCore/ValueMapper.cs`:
| Line | Warning | Detail |
|------|---------|--------|
| 122 | `CS8625` | `null` passed to `ISet<string> ignoredProperties` (non-nullable in signature with `Nullable enable`) |
| 144 | `CS8625` | Same — `MapList` overload |
| 234 | `CS8600` | Possible null assigned to non-nullable `PropertyInfo src` |
| 239 | `CS8600` | Same — `TryGetValue` out param |
| 241 | `CS8600` | Same — `FirstOrDefault` result |

The public signatures declare `ISet<string> ignoredProperties = null` with `Nullable enable`, which is inconsistent. The `PropertyInfo` variables at lines 234–241 can legitimately be null (property not found) and are guarded by `if (src == null) continue` at line 249.

**Suggested action**: Annotate the parameters as `ISet<string>? ignoredProperties = null` and the locals as `PropertyInfo? src`. These are source-only changes with no behavioural effect and should be covered by existing tests.

---

## Intentional Constraints (not defects)

| Constraint | Location | Note |
|------------|----------|------|
| `TDestination : new()` required | All `Map`/`MapList`/`PreWarmMapping`/`Clear` methods | Constructor injection not supported |
| No circular-reference protection | `CreateDeepMapping` | Infinite recursion on cyclic object graphs |
| `List<T>` shallow-copies elements | `CopyList<T>` helper | Complex objects inside a list are not recursively mapped |
| Zero runtime NuGet dependencies | `ValueMapper.csproj` | Must remain BCL-only |
