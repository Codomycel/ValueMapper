# MapList with afterMap

Maps a list, then runs your code for each pair.

**Why:** Computed values for many items.

**When to use:** List responses with a few custom fields.

## Reference

```csharp
public static List<TDestination> MapList<TSource, TDestination>(IEnumerable<TSource> list, Action<TSource, TDestination> afterMap, ISet<string>? ignoredProperties = null)
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** `list`; `afterMap`; `ignoredProperties` (optional): destination property names to leave unset. With it, the slower general path is used.

**Returns:** A new list.

**Behaviour:** `afterMap` runs in order on the calling thread, after all items are mapped.

**Null handling:** A `null` list, item or `afterMap` throws.

**Errors:** `ArgumentNullException`; exceptions from `afterMap` are not caught.

**Limitations:** Added after 1.2.7.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/AfterMap.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/AfterMap.txt)]

## Common mistakes

- Relying on `afterMap` running while mapping is in progress.

## Performance

The callback is sequential.
