# Map

Creates a new object of another type and fills it with matching values.

**Why:** It replaces hand-written property-by-property copying.

**When to use:** Turning an entity into a DTO, a request into a model, a model into a response.

## Reference

```csharp
public static TDestination Map<TSource, TDestination>(TSource source, ISet<string>? ignoredProperties = null)
```

Generic parameters: `TSource` is the type read; `TDestination` is the type written (public parameterless constructor required).

**Parameters:** `source`: the object to read. `ignoredProperties` (optional): destination property names to leave unset. With it, the slower general path is used.

**Returns:** The new object, or `source` itself when both types are identical and nothing is ignored.

**Behaviour:** Names match ignoring case; nested objects, collections and dictionaries are mapped; unmatched destination properties keep their initial values.

**Null handling:** A `null` source throws. A `null` property is normally copied as `null`; a `null` nullable value leaves a non-nullable destination unchanged.

**Errors:** `ArgumentNullException` for a `null` source; `ArgumentException` for text that names no enum value.

**Limitations:** See [known limitations](../guides/limitations.md).

## Examples

### Basic

[!code-csharp[](../../ValueMapper/Examples/QuickStart.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/QuickStart.txt)]

### Nested objects

[!code-csharp[](../../ValueMapper/Examples/NestedObjects.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/NestedObjects.txt)]

### Conversions

[!code-csharp[](../../ValueMapper/Examples/Conversions.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Conversions.txt)]

### Attributes

[!code-csharp[](../../ValueMapper/Examples/Attributes.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Attributes.txt)]

### Ignoring per call

[!code-csharp[](../../ValueMapper/Examples/IgnoreAtRuntime.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/IgnoreAtRuntime.txt)]

### Circular references

[!code-csharp[](../../ValueMapper/Examples/CircularReferences.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/CircularReferences.txt)]

### ASP.NET Core

[!code-csharp[](../../ValueMapper/Examples/WebApi.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/WebApi.txt)]

### Concurrent use

[!code-csharp[](../../ValueMapper/Examples/Concurrency.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Concurrency.txt)]

## Common mistakes

- Expecting a copy when both types are the same.
- Expecting flattening: `Address.City` does not fill `AddressCity`.

## Performance

The mapping is compiled on first use; later calls are close to hand-written code for flat types. See [benchmarks](../benchmarks/index.md).
