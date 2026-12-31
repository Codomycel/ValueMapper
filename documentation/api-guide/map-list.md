# MapList

Maps every item of a collection into a new list.

**Why:** One call instead of a loop.

**When to use:** Query results and API collections.

## Reference

```csharp
public static List<TDestination> MapList<TSource, TDestination>(IEnumerable<TSource> list, ISet<string>? ignoredProperties = null)
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** `list`: items to read; `ignoredProperties` (optional): destination property names to leave unset. With it, the slower general path is used.

**Returns:** A new list in source order.

**Behaviour:** The source is enumerated once. From 200 items the work may use up to 8 threads (1,500 for simple pairs that are faster on one thread). With identical types the list holds the source instances.

**Null handling:** A `null` list or item throws.

**Errors:** `ArgumentNullException` with the index of a `null` item.

**Limitations:** Destination constructors and setters must be thread-safe for large inputs.

## Examples

### Lists, arrays and appending

[!code-csharp[](../../ValueMapper/Examples/Collections.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Collections.txt)]

### Errors

[!code-csharp[](../../ValueMapper/Examples/Errors.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Errors.txt)]

## Common mistakes

- Passing a list that contains `null`.
- Assuming the calling thread does all the work (thread-local state, `DbContext`).

## Performance

Prefer it to calling `Map` in a loop. It allocates more than a single-threaded loop when it runs in parallel.
