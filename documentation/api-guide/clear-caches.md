# ClearCaches

Discards all cached mappings.

**Why:** Tests or unloading scenarios.

**When to use:** Seldom.

## Reference

```csharp
public static void ClearCaches()
```

No generic parameters.

**Parameters:** None.

**Returns:** Nothing.

**Behaviour:** Every mapping is rebuilt on next use.

**Null handling:** Not applicable.

**Errors:** None.

**Limitations:** Affects the whole process.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/Diagnostics.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Diagnostics.txt)]

## Common mistakes

- Calling it to "free memory" in a busy service.

## Performance

Every pair pays compilation again.
