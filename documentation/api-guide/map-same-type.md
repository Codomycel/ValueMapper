# Map (same type)

Returns the object you pass in.

**Why:** It lets generic code call `Map` without a special case. It does **not** clone.

**When to use:** When source and destination types are identical.

## Reference

```csharp
public static T Map<T>(T source)
```

Generic parameter: `T`, the type of the value.

**Parameters:** `source`: any value.

**Returns:** The same instance.

**Behaviour:** Nothing is read or written.

**Null handling:** `null` returns `null`.

**Errors:** None.

**Limitations:** Not a copy.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/SameType.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/SameType.txt)]

## Common mistakes

- Using it to clone an object, then changing the "copy".

## Performance

No allocation.
