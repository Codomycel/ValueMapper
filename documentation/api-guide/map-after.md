# Map with afterMap

Maps, then runs your code on the result.

**Why:** For values the mapper cannot work out, such as computed or formatted fields.

**When to use:** A few properties need custom logic.

## Reference

```csharp
public static TDestination Map<TSource, TDestination>(TSource source, Action<TSource, TDestination> afterMap, ISet<string>? ignoredProperties = null)
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** `source`; `afterMap`: called with source and destination; `ignoredProperties` (optional): destination property names to leave unset. With it, the slower general path is used.

**Returns:** The destination object.

**Behaviour:** `afterMap` runs once, after mapping. With identical types the destination is the source itself, so changes affect it.

**Null handling:** A `null` source throws; a `null` `afterMap` is skipped.

**Errors:** Exceptions from `afterMap` are not caught.

**Limitations:** Added after 1.2.7.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/AfterMap.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/AfterMap.txt)]

## Common mistakes

- Modifying the source inside `afterMap`.

## Performance

Adds only the cost of the delegate call.
