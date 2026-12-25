# ValueMapper — Architecture

**Assessed commit**: `5a0a3d4bc59bf813c5051f13cd1a96f6d1b0f560`
**Source file**: `ValueMapper/ValueMapperCore/ValueMapper.cs`

---

## Public API (`ValueMapperUtility.ValueMapper`)

| Method | Signature | Notes |
|--------|-----------|-------|
| `Map<T>` | `T Map<T>(T source)` | Identity fast-path, no allocation |
| `Map` | `TDst Map<TSrc,TDst>(TSrc source, ISet<string>? ignored = null) where TDst : new()` | Single object |
| `MapList` | `List<TDst> MapList<TSrc,TDst>(IEnumerable<TSrc>, ISet<string>?) where TDst : new()` | Collection |
| `PreWarmMapping` | `void PreWarmMapping<TSrc,TDst>() where TDst : new()` | Eager cache init |
| `Clear` | `void Clear<TSrc,TDst>() where TDst : new()` | Lazy invalidation |
| `ClearCaches` | `void ClearCaches()` | Clears property + ignored-property dicts only |

---

## Mapping Execution Flow

```
Map<TSrc,TDst>(source, ignored)
  │
  ├─ null guard → ArgumentNullException
  ├─ same-type + no ignored → return (TDst)(object)source  [fast path]
  │
  └─ StaticMapper<TSrc,TDst>.GetMap()
       │  returns cached Action<TSrc,TDst,ISet<string>>
       │  (rebuilt lazily if _isCleared == true)
       │
       └─ new TDst()
          action(source, dest, ignored)
            └─ for each MappingEntry in mappingsArray:
                 if ignored?.Contains(entry.Name) → skip
                 InvokeMapping(entry, source, dest)
                   ├─ TypeCode.Object / IsEnum → InvokeMappingObject (boxed)
                   └─ primitive TypeCode    → InvokeMappingTyped<T> (unboxed)
```

---

## Expression Compilation (`BuildMap`)

Called once per type pair by `StaticMapper`'s static constructor. Steps:

1. Reflect writable destination properties; build `alwaysIgnore` set from `[ValueMapperIgnore]`.
2. For each destination property not in `alwaysIgnore`:
   a. Resolve source property: `[ValueMapperMapping]` on dst → named source; else name match (case-insensitive); else `[ValueMapperMapping]` on source naming this dst.
   b. Choose mapping path (in priority order):
      - **string → enum**: `Enum.Parse(ignoreCase:true)` — throws `ArgumentException` on invalid value
      - **IsCollection on both sides**: `List<T>` → `CopyList<T>` (new instance, shallow); others → reference copy
      - **Complex type (both sides, different types)**: `CreateDeepMapping` → `MethodInfo.Invoke` at runtime
      - **Normal**: `CreateConverter` → cached `Converter<TSrc,TDst>.Convert` compiled to typed delegate
3. All `MappingEntry` structs collected into an array for cache-friendly iteration.

---

## Cache Management

| Cache | Type | Lifetime | Invalidation |
|-------|------|----------|--------------|
| `StaticMapper<TSrc,TDst>.Map` | `static Action<...>` | Per type-pair, CLR-once | `MarkCleared()` sets volatile flag; rebuilt lazily on next `GetMap()` call |
| `Converter<TSrc,TDst>.Convert` | `static readonly Func<...>` | Immutable | Never |
| `_propertyCache` | `ConcurrentDictionary<Type, PropertyInfo[]>` | App lifetime | `ClearCaches()` |
| `_typeIgnoredCache` | `ConcurrentDictionary<Type, HashSet<string>>` | App lifetime | `ClearCaches()` |

**Note**: `ClearCaches()` does NOT invalidate `StaticMapper` delegates. `Clear<TSrc,TDst>()` invalidates only the specific pair's delegate (via volatile flag). See `known-issues.md` for the concurrency concern.

---

## Parallel Collection Mapping

```
MapList(list, ignored)
  array.Length < 200   → sequential foreach loop
  array.Length >= 200  → Parallel.For(0, array.Length,
                           new ParallelOptions {
                             MaxDegreeOfParallelism = min(CPU count, 8)
                           }, i => { ... })
```

Constants: `PARALLEL_THRESHOLD = 200`, `MAX_DEGREE_OF_PARALLELISM = 8`.

---

## Attribute Handling

Both attributes live in `ValueMapperUtility.Attribute`, target `AttributeTargets.Property`.

- `[ValueMapperIgnore]` — destination property only; collected into `HashSet<string> alwaysIgnore` at build time; mapping skipped permanently.
- `[ValueMapperMapping(string sourcePropertyName)]` — primarily on destination property: `sourcePropertyName` names the source property to read from. When placed on a source property, `sourcePropertyName` is interpreted as the destination property name (counter-intuitive — see `known-issues.md`).

---

## Architectural Constraints

- `TDestination : new()` — required; constructor injection not supported.
- No circular-reference guard — infinite recursion if object graph has cycles.
- No deep-clone for dictionaries — reference is copied as-is.
- `List<T>` elements are shallow-copied — complex objects inside a list are not recursively mapped.
- Zero runtime NuGet dependencies — must stay BCL-only.
- Public API surface is stable — no removals or signature changes without a version bump.
