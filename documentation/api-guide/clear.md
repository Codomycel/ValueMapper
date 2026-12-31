# Clear

Discards the cached mapping for one pair.

**Why:** Rarely needed; mainly for tests.

**When to use:** Tests that need a fresh mapping.

## Reference

```csharp
public static void Clear<TSource, TDestination>()
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** None.

**Returns:** Nothing.

**Behaviour:** The mapping is rebuilt on next use.

**Null handling:** Not applicable.

**Errors:** None.

**Limitations:** Converter caches remain.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/Diagnostics.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Diagnostics.txt)]

## Common mistakes

- Calling it regularly.

## Performance

The next call compiles again.
