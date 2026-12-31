# PreWarmMapping

Prepares a mapping before it is needed.

**Why:** The first mapping of a pair compiles code, which takes milliseconds.

**When to use:** At application start-up.

## Reference

```csharp
public static void PreWarmMapping<TSource, TDestination>()
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** None.

**Returns:** Nothing.

**Behaviour:** Builds and caches the first-stage mapping.

**Null handling:** Not applicable.

**Errors:** None expected.

**Limitations:** The second, faster stage is still built after 32 uses.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/Diagnostics.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Diagnostics.txt)]

## Common mistakes

- Warming inside request code.

## Performance

Moves cost from the first request to start-up.
