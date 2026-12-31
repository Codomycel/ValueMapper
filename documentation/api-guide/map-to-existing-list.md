# MapToExistingList

Appends mapped items to a list you already have.

**Why:** Combine several sources, or keep a prepared list.

**When to use:** Paging, merging, pre-sized lists.

## Reference

```csharp
public static void MapToExistingList<TSource, TDestination>(IEnumerable<TSource> source, List<TDestination> destination, ISet<string>? ignoredProperties = null)
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** `source`; `destination`: list to append to; `ignoredProperties` (optional): destination property names to leave unset. With it, the slower general path is used.

**Returns:** Nothing.

**Behaviour:** Existing entries are kept. Always single-threaded.

**Null handling:** `null` source or destination list throws; a `null` item appends an object with initial values.

**Errors:** `ArgumentNullException`.

**Limitations:** It appends; it does not update matching entries. Added after 1.2.7.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/Collections.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Collections.txt)]

## Common mistakes

- Expecting the list to be cleared first.

## Performance

Good for large lists when you want one thread and fewer allocations.
