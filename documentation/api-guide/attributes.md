# Attributes

Rename or skip a property.

**Why:** Names differ, or a value must not be copied.

**When to use:** On DTO definitions.

## Reference

```csharp
[ValueMapperMapping("SourceName")]
[ValueMapperIgnore]
```

Namespace: `ValueMapperUtility.Attribute`.

**Parameters:** `ValueMapperMapping` takes the source property name.

**Returns:** Not applicable.

**Behaviour:** Put both on the destination property. On a source property, `ValueMapperMapping` names the destination property instead.

**Null handling:** Not applicable.

**Errors:** A name that matches nothing leaves the property unset.

**Limitations:** No expressions or converters.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/Attributes.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Attributes.txt)]

## Common mistakes

- Using `nameof` of the destination property instead of the source.

## Performance

No cost after the mapping is built.
