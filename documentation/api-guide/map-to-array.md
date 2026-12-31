# MapToArray

Maps a collection into a new array.

**Why:** Avoids building a list and then copying it.

**When to use:** When the result type is an array.

## Reference

```csharp
public static TDestination[] MapToArray<TSource, TDestination>(IEnumerable<TSource> source, ISet<string>? ignoredProperties = null)
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** `source`; `ignoredProperties` (optional): destination property names to leave unset. With it, the slower general path is used.

**Returns:** A new array in source order.

**Behaviour:** From 200 items up to 8 threads are used.

**Null handling:** A `null` source or item throws; null items are kept when both types are identical.

**Errors:** `ArgumentNullException` with the index.

**Limitations:** Destination constructors and setters must be thread-safe for large inputs. Added after 1.2.7.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/Collections.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Collections.txt)]

## Common mistakes

- Calling `MapList(...).ToArray()` instead.

## Performance

One array allocation for the result.
