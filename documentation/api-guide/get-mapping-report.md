# GetMappingReport

Shows which destination properties have a source.

**Why:** Catch a renamed or forgotten property early.

**When to use:** Unit tests and debugging.

## Reference

```csharp
public static MappingReport GetMappingReport<TSource, TDestination>()
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** None.

**Returns:** A `MappingReport` with `MappedProperties`, `IgnoredProperties` and `UnmappedProperties`.

**Behaviour:** Matches names and attributes; no objects are mapped.

**Null handling:** Not applicable.

**Errors:** None.

**Limitations:** It does not check that types can be converted. Added after 1.2.7.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/Diagnostics.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Diagnostics.txt)]

## Common mistakes

- Treating "mapped" as a guarantee of a value.

## Performance

Uses reflection; do not call it per request.
