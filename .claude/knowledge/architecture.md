# ValueMapper — Architecture

**Assessed commit**: `a8d9f39`
**Source file**: `ValueMapper/ValueMapperCore/ValueMapper.cs` (public API list: see `CLAUDE.md`)

## Execution flow

```
Map<TSrc,TDst>(source, ignored)
  null guard -> ArgumentNullException
  same type and no ignored set -> return source (reference fast path)
  StaticMapper<TSrc,TDst>.GetMap()      cached Action<TSrc,TDst,ISet<string>?>
  new TDst(); action(source, dest, ignored)
    per MappingEntry, skipping ignored names:
      HasValue false (null T? into non-nullable) -> destination left untouched
      Nullable<T> destination      -> InvokeMappingNullable (DynamicInvoke)
      enum / TypeCode.Object       -> InvokeMappingObject (DynamicInvoke for value types)
      primitive TypeCode           -> InvokeMappingTyped<T> (unboxed)
```

## Building a map (`BuildMap`)

Writable destination properties minus `[ValueMapperIgnore]`, readable source properties,
indexers excluded. Source resolution: attribute on destination, else case-insensitive name,
else attribute on a source property. Then, in order:

1. string to enum: `Enum.Parse` (ignore case); empty gives the zero value.
2. Both collections (`CreateCollectionMapping`): `List<>` via `CopyList` or
   `CopyListWithConvert`; `Dictionary<,>`/`IDictionary<,>` via `CopyDictionary`; arrays via
   `CopyArray`; anything else is a reference copy.
3. Both complex (`IsComplexType`: class with parameterless ctor and properties): same type uses
   `MapComplexSameType` (compiled); different types reflectively call the two-parameter
   `Map<,>` under the `MaxMappingDepth` guard (`[ThreadStatic]` counter).
4. Otherwise `CreatePropertyMapping` with `Converter<S,D>` (`BuildConverter`): identity,
   nullable destination, nullable source (`BuildFromNullableConverter`), enum, Guid and
   TimeSpan with string, numeric/string (compiled
   `Convert.ToXxx`), then `Convert.ChangeType`.

## Caches

| Cache | Invalidation |
|-------|--------------|
| `StaticMapper<S,D>.Map` (volatile) | `Clear<S,D>()` flag or `ClearCaches()` version bump; rebuilt on next `GetMap()` under a lock |
| `Converter<S,D>.Convert` | Never |
| `_propertyCache`, `_typeIgnoredCache` | `ClearCaches()` |

## Collections

`MapList` and `MapToArray` use `Parallel.For` from 200 items (max 8 threads) and rethrow the
first inner exception instead of `AggregateException`. Both reject null items (`MapToArray` keeps
them for identical types with no ignore set). `MapToExistingList` is sequential.
The `afterMap` overload of `MapList` invokes callbacks sequentially after mapping.
Behavioural limits are listed in `known-issues.md`.
