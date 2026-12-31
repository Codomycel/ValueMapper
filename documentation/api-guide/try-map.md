# TryMap

Maps and tells you whether it worked, without throwing.

**Why:** Input from users or files may not be valid.

**When to use:** Imports, message handlers, anywhere a failed record should not stop the work.

## Reference

```csharp
public static bool TryMap<TSource, TDestination>(TSource source, out TDestination destination, ISet<string> ignoredProperties = null)
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** `source`; `destination`: receives the result; `ignoredProperties` (optional): destination property names to leave unset. With it, the slower general path is used.

**Returns:** `true` on success, `false` if mapping threw.

**Behaviour:** On failure `destination` is the default value (`null` for classes).

**Null handling:** A `null` source returns `false`.

**Errors:** `OutOfMemoryException` is not caught.

**Limitations:** A conversion that only leaves a property unset still returns `true`; the reason for a failure is not returned. Added after 1.2.7.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/Errors.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Errors.txt)]

## Common mistakes

- Treating `true` as proof that every property was converted.

## Performance

Failures cost an exception internally.
