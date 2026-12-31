# MaxMappingDepth

Limits how deep nested objects are followed.

**Why:** Prevents cyclic data from overflowing the stack.

**When to use:** Very deep models, or to stop cycles sooner.

## Reference

```csharp
public static int MaxMappingDepth { get; set; }
```

No generic parameters.

**Parameters:** An integer, default 32.

**Returns:** The current limit.

**Behaviour:** Deeper objects are `null`.

**Null handling:** Not applicable.

**Errors:** None.

**Limitations:** Process-wide; does not limit nesting between identical types. Added after 1.2.7.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/CircularReferences.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/CircularReferences.txt)]

## Common mistakes

- Changing it per request.

## Performance

Deeper limits cost more on cyclic data.
