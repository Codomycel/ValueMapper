# MapToExisting

Writes onto an object you already have.

**Why:** Keeps the identity and the unmapped values of a loaded object.

**When to use:** Applying an update request to an entity.

## Reference

```csharp
public static TDestination MapToExisting<TSource, TDestination>(TSource source, TDestination destination, ISet<string> ignoredProperties = null)
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** `source`; `destination`: the object to update; `ignoredProperties` (optional): destination property names to leave unset. With it, the slower general path is used.

**Returns:** `destination`.

**Behaviour:** Every matched property is overwritten, including with `null`. Unmatched properties are left alone.

**Null handling:** `null` source or destination throws.

**Errors:** `ArgumentNullException`; `ArgumentException` for invalid enum text.

**Limitations:** Nested objects and collections are replaced, not merged. Added after 1.2.7.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/ExistingObject.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/ExistingObject.txt)]

## Common mistakes

- Expecting `null` source values to be skipped. Use `ignoredProperties` for that.

## Performance

Allocates no destination object.
