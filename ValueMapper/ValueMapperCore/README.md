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

## Records and immutable types

Not in a published release yet. `Create` and `CreateList` need no parameterless constructor:

```csharp
public record PersonDto(int Id, string Name);

PersonDto dto = ValueMapper.Create<Person, PersonDto>(person);
```

The constructor with the most parameters matched by source properties is used, unmatched
parameters need a default value, and remaining writable properties are assigned afterwards.
`GetCreationReport<TSource, TDestination>()` lists the properties left as constructed.

## Not supported

Flattening, constructor or record-constructor mapping, custom value resolvers and a
configuration API.

## Upgrading from 1.2.x

Some results changed: dictionaries and arrays are now copied, and several values that used to be
left `null` or default are now mapped. Read the upgrade guide before upgrading.

## Documentation

Guides, API reference, examples and benchmarks: https://codomycel.github.io/ValueMapper/

Licensed under MIT.
