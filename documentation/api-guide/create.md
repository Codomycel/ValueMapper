# Create and CreateList

Creates destinations that are built through a constructor: positional records, get-only classes and
types with `required` members.

> Preview: available from 1.4.0-preview.1; not in the stable version 1.3.0.

**Why:** `Map` needs a public parameterless constructor.

**When to use:** When `Map` does not compile for your destination type.

## Reference

```csharp
public static TDestination Create<TSource, TDestination>(TSource source)
public static List<TDestination> CreateList<TSource, TDestination>(IEnumerable<TSource> items)
public static MappingReport GetCreationReport<TSource, TDestination>()
```

**Behaviour:** A type with a public parameterless constructor and no `required` members maps as with
`Map`. Otherwise the public constructor with the most parameters matched by source properties is
used; unmatched parameters need a default value. Other writable and `init` properties are set during
construction. `GetCreationReport` also lists get-only properties.

**Null handling:** A `null` source or item throws `ArgumentNullException`.

**Errors:** `InvalidOperationException` when no constructor can be satisfied, two match equally
well, or a required member has no source. A throwing constructor arrives as
`TargetInvocationException`.

**Limitations:** `CreateList` uses one thread for constructed destinations. There is no overload for
ignored properties or an existing instance.

## Examples

### Example

[!code-csharp[](../../ValueMapper/Examples/Constructors.cs#full)]

Expected output:

[!code-text[](../../ValueMapper/Examples/Expected/Constructors.txt)]

## Common mistakes

- Expecting `Map` to accept a positional record.

## Performance

The construction is compiled once per pair, or generated at build time for simple constructors.
