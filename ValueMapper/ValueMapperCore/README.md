# ValueMapper

A lightweight object-to-object mapper for .NET with no dependencies and no configuration.

```shell
dotnet add package ValueMapper
```

```csharp
using ValueMapperUtility;

var dto = ValueMapper.Map<Customer, CustomerDto>(customer);
var list = ValueMapper.MapList<Customer, CustomerDto>(customers);
```

Properties are matched by name, ignoring case. The destination type needs a public parameterless constructor.

```csharp
using ValueMapperUtility.Attribute;

public class CustomerDto
{
    [ValueMapperMapping("FullName")]   // read from the source property "FullName"
    public string Name { get; set; }

    [ValueMapperIgnore]                // never written
    public string Secret { get; set; }
}
```

## What it maps

- Flat and nested objects
- Lists, arrays and dictionaries (copied, not shared with the source)
- Enum, string, number, `Guid`, `TimeSpan` and nullable conversions
- Existing destination objects (`MapToExisting`, `MapToExistingList`)

## Source generator (preview)

From 1.4.0-preview.1 the package generates mapping code while your application builds, for the pairs it can
map exactly as the runtime engine does; all others keep using the runtime engine. Nothing to
configure. Set `<ValueMapperGeneration>false</ValueMapperGeneration>` to turn it off.
`dotnet add package ValueMapper --version 1.4.0-preview.1`. The stable release is 1.3.0.

## Records and immutable types

From 1.4.0-preview.1, `Create` and `CreateList` need no parameterless constructor:

```csharp
public record PersonDto(int Id, string Name);

PersonDto dto = ValueMapper.Create<Person, PersonDto>(person);
```

The constructor with the most parameters matched by source properties is used, unmatched
parameters need a default value, and remaining writable properties are assigned afterwards.
`GetCreationReport<TSource, TDestination>()` lists the properties left as constructed.

## Not supported

Flattening, custom value resolvers, a configuration API, trimming and Native AOT.

## Upgrading from 1.2.x

Some results changed: dictionaries and arrays are now copied, and several values that used to be
left `null` or default are now mapped. Read the upgrade guide before upgrading.

## Documentation

Guides, API reference, examples and benchmarks: https://codomycel.github.io/ValueMapper/

Licensed under MIT.
