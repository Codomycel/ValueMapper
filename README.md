# ValueMapper

A lightweight object-to-object mapper for .NET with no third-party runtime dependencies.
Namespace: `ValueMapperUtility`. License: MIT.

It copies public properties from one object to another, matching them by name
(case-insensitive) or by attribute. The mapping for each source/destination pair is built on
first use with reflection and compiled expression trees, then cached. Flat primitive properties
run through compiled delegates; some paths (nullable, enum and value-type properties, and
nested objects of differing types) still use reflection-based invocation.

## Installation

```shell
dotnet add package ValueMapper
```

The library targets **.NET 6** (`net6.0`) and can be referenced from .NET 6 or later.

> **This README describes the `main` branch, which is ahead of the latest NuGet release
> (1.2.7).** The `afterMap` overloads, `TryMap`, `MapToExisting`, `MapToExistingList`,
> `MapToArray`, `GetMappingReport` and `MaxMappingDepth` are not in 1.2.7, and some behaviour
> described below may differ there. To use them now, reference
> `ValueMapper/ValueMapperCore/ValueMapper.csproj` from a clone of this repository.

## Quick start

```csharp
using ValueMapperUtility;

var person = new Person { Name = "Ada", Age = 36 };
PersonDto dto = ValueMapper.Map<Person, PersonDto>(person);

Console.WriteLine($"{dto.Name}, {dto.Age}"); // Ada, 36

public class Person
{
    public string Name { get; set; } = "";
    public int Age { get; set; }
}

public class PersonDto
{
    public string Name { get; set; } = "";
    public int Age { get; set; }
}
```

Mapping rules:

- The destination type needs a public parameterless constructor (`new()`). Use classes: struct
  destinations are not populated.
- Only public instance properties are considered, not fields or indexers.
- Destination properties without a setter, or without a matching source, keep their initial value.
- A `null` source object throws `ArgumentNullException`.
- When `TSource` and `TDestination` are the same type and nothing is ignored, `Map` returns the
  **source instance itself**, not a copy.

## Nested objects

Nested classes are mapped property by property into new instances.

```csharp
using ValueMapperUtility;

var order = new Order { Id = 1, Customer = new Customer { Name = "Ada" } };
var dto = ValueMapper.Map<Order, OrderDto>(order);

Console.WriteLine(dto.Customer?.Name); // Ada

public class Order
{
    public int Id { get; set; }
    public Customer? Customer { get; set; }
}

public class Customer
{
    public string Name { get; set; } = "";
}

public class OrderDto
{
    public int Id { get; set; }
    public CustomerDto? Customer { get; set; }
}

public class CustomerDto
{
    public string Name { get; set; } = "";
}
```

`MaxMappingDepth` (default 32) limits recursion between **different** nested types; beyond it
the nested property is `null`. A nested property whose type is the **same** on both sides has no
depth guard, so a cycle through such properties causes a stack overflow.

## Collections and dictionaries

### Mapping a collection of objects

```csharp
using ValueMapperUtility;

var items = new[] { new Item { Name = "a" }, new Item { Name = "b" } };

List<ItemDto> list = ValueMapper.MapList<Item, ItemDto>(items);
ItemDto[] array = ValueMapper.MapToArray<Item, ItemDto>(items);

var existing = new List<ItemDto> { new ItemDto { Name = "kept" } };
ValueMapper.MapToExistingList<Item, ItemDto>(items, existing);

Console.WriteLine($"{list.Count} {array.Length} {existing.Count}"); // 2 2 3

public class Item
{
    public string Name { get; set; } = "";
}

public class ItemDto
{
    public string Name { get; set; } = "";
}
```

- `MapList` and `MapToArray` process 200 or more items in parallel (at most 8 threads),
  preserving order. `MapToExistingList` is sequential and appends to the list.
- `null` items: `MapList` and `MapToArray` throw `ArgumentNullException`; `MapToExistingList`
  appends an object with default values.
- With identical types and nothing ignored, `MapList` returns a new list holding the **original
  instances** (including any `null` items). `MapToArray` creates new objects, keeping `null` items.

### Collection properties

```csharp
using ValueMapperUtility;

var source = new Basket
{
    Tags = new List<string> { "new" },
    Codes = new[] { 1, 2 },
    Stock = new Dictionary<string, int> { ["apple"] = 3 },
    Sizes = new List<int> { 4, 5 }
};
var copy = ValueMapper.Map<Basket, BasketDto>(source);

Console.WriteLine(ReferenceEquals(source.Tags, copy.Tags));   // False
Console.WriteLine(ReferenceEquals(source.Stock, copy.Stock)); // False
Console.WriteLine(string.Join(",", copy.Codes!));             // 1,2
Console.WriteLine(string.Join(",", copy.Sizes!));             // 4,5
Console.WriteLine(ValueMapper.Map<Basket, BasketDto>(new Basket()).Tags is null); // True

public class Basket
{
    public List<string>? Tags { get; set; }
    public int[]? Codes { get; set; }
    public Dictionary<string, int>? Stock { get; set; }
    public List<int>? Sizes { get; set; }
}

public class BasketDto
{
    public List<string>? Tags { get; set; }
    public int[]? Codes { get; set; }
    public Dictionary<string, int>? Stock { get; set; }
    public int[]? Sizes { get; set; } // List<int> to int[]
}
```

With matching element types, `List<T>`, arrays and `Dictionary<TKey,TValue>` properties (also
`IDictionary<TKey,TValue>` destinations) become new containers holding the **same element
instances**, and a `null` source stays `null`. Other collection types are assigned by reference
when compatible. See [Limitations](#limitations) before mapping between different element types.

## Type conversions and nullables

```csharp
using ValueMapperUtility;

var source = new Raw
{
    Count = 7,
    Price = "42",
    Color = "green",
    Key = "3f2504e0-4f89-11d3-9a0c-0305e82c3301",
    Bad = "not a number",
    Score = null
};
var result = ValueMapper.Map<Raw, Typed>(source);

Console.WriteLine($"{result.Count} {result.Price} {result.Color}"); // 7 42 Green
Console.WriteLine(result.Key);             // 3f2504e0-4f89-11d3-9a0c-0305e82c3301
Console.WriteLine(result.Bad);             // 0
Console.WriteLine(result.Score);           // -1
Console.WriteLine(result.Missing is null); // True

public enum Color { Red, Green }

public class Raw
{
    public int Count { get; set; }
    public string Price { get; set; } = "";
    public string Color { get; set; } = "";
    public string Key { get; set; } = "";
    public string Bad { get; set; } = "";
    public int? Score { get; set; }
    public string? Missing { get; set; }
}

public class Typed
{
    public long Count { get; set; }
    public int? Price { get; set; }
    public Color Color { get; set; }
    public Guid Key { get; set; }
    public int Bad { get; set; }
    public int Score { get; set; } = -1;
    public int? Missing { get; set; }
}
```

| From / to | Behaviour |
|-----------|-----------|
| Numeric and `string` | `System.Convert` (current culture); a failed conversion gives the default value |
| `string` to enum | Case-insensitive; empty gives the zero value; an unknown name throws `ArgumentException` |
| Number to enum, enum to number or `string` | Supported |
| `Guid`, `TimeSpan` and `string` | Unparseable input gives `Guid.Empty` / `TimeSpan.Zero` |
| `string` to `U?` | A `null` source gives `null` |
| `T?` to non-nullable | A `null` source leaves the destination's initial value |
| Anything else | `Convert.ChangeType`; a failed conversion gives the default value |

Most conversion failures are silent. Converting one enum type to a different enum type is one
of them: it produces the zero value.

## Attributes

Namespace `ValueMapperUtility.Attribute`. Put both on the **destination** type.

```csharp
using ValueMapperUtility;
using ValueMapperUtility.Attribute;

var user = new User { FirstName = "Ada", Password = "secret" };
var view = ValueMapper.Map<User, UserView>(user);

Console.WriteLine(view.GivenName);      // Ada
Console.WriteLine(view.Password == ""); // True

public class User
{
    public string FirstName { get; set; } = "";
    public string Password { get; set; } = "";
}

public class UserView
{
    [ValueMapperMapping("FirstName")] // source property to read
    public string GivenName { get; set; } = "";

    [ValueMapperIgnore]
    public string Password { get; set; } = "";
}
```

`[ValueMapperIgnore]` on a source property has no effect (unless source and destination are the
same class). `[ValueMapperMapping]` on a source property, naming the destination property, is
also honoured when no source property matches by name; prefer the destination form.

## Run-time ignores, `afterMap`, `TryMap` and existing instances

```csharp
using ValueMapperUtility;

var source = new Source { Name = "Ada", Age = 36 };
var ignored = new HashSet<string> { nameof(Target.Age) };

var partial = ValueMapper.Map<Source, Target>(source, ignored);
Console.WriteLine($"{partial.Name} {partial.Age}"); // Ada 0

var custom = ValueMapper.Map<Source, Target>(source, (s, d) => d.Label = $"{s.Name} ({s.Age})");
Console.WriteLine(custom.Label); // Ada (36)

var list = ValueMapper.MapList<Source, Target>(new[] { source }, (s, d) => d.Label = s.Name);
Console.WriteLine(list[0].Label); // Ada

bool ok = ValueMapper.TryMap<Source, Target>(source, out var mapped);
Console.WriteLine($"{ok} {mapped!.Name}"); // True Ada

var target = new Target { Label = "keep me" };
ValueMapper.MapToExisting<Source, Target>(source, target);
Console.WriteLine($"{target.Name}, {target.Label}"); // Ada, keep me

public class Source
{
    public string Name { get; set; } = "";
    public int Age { get; set; }
}

public class Target
{
    public string Name { get; set; } = "";
    public int Age { get; set; }
    public string Label { get; set; } = "";
}
```

Ignored names are **destination** property names, compared using the set's own comparer
(case-sensitive for a default `HashSet<string>`), and apply to the top-level object only.
`afterMap` callbacks for `MapList` run sequentially, after all items are mapped.

## Diagnostics and cache management

```csharp
using ValueMapperUtility;

MappingReport report = ValueMapper.GetMappingReport<Source, Target>();
Console.WriteLine(string.Join(",", report.MappedProperties));   // Name
Console.WriteLine(report.IgnoredProperties.Count);              // 0
Console.WriteLine(string.Join(",", report.UnmappedProperties)); // Nickname

ValueMapper.PreWarmMapping<Source, Target>(); // build now instead of on first use
ValueMapper.Clear<Source, Target>();          // rebuild this pair on next use
ValueMapper.ClearCaches();                    // rebuild all pairs on next use

public class Source
{
    public string Name { get; set; } = "";
}

public class Target
{
    public string Name { get; set; } = "";
    public string Nickname { get; set; } = "";
}
```

`GetMappingReport` reports whether each settable destination property has a readable source. It
does not check that the types can be converted. `ClearCaches` does not discard the cached value
converters.

## API reference

All members are static, on `ValueMapper`. Every `TDestination` except in `Map<T>` requires
`new()`. `ignored` stands for the optional `ISet<string>` parameter `ignoredProperties`.

| Member | Returns |
|--------|---------|
| `Map<T>(T source)` | `source` unchanged |
| `Map<TSource,TDestination>(source, ignored)` | `TDestination` |
| `Map<TSource,TDestination>(source, Action<TSource,TDestination> afterMap, ignored)` | `TDestination` |
| `TryMap<TSource,TDestination>(source, out destination, ignored)` | `bool`; `false` instead of throwing |
| `MapToExisting<TSource,TDestination>(source, destination, ignored)` | the same `destination` |
| `MapList<TSource,TDestination>(IEnumerable<TSource> list, ignored)` | `List<TDestination>` |
| `MapList<TSource,TDestination>(list, afterMap, ignored)` | `List<TDestination>` |
| `MapToExistingList<TSource,TDestination>(source, List<TDestination> destination, ignored)` | `void` |
| `MapToArray<TSource,TDestination>(source, ignored)` | `TDestination[]` |
| `GetMappingReport<TSource,TDestination>()` | `MappingReport` |
| `PreWarmMapping<TSource,TDestination>()` | `void` |
| `Clear<TSource,TDestination>()` | `void` |
| `ClearCaches()` | `void` |
| `MaxMappingDepth` | `int` property, default 32 |

## Thread safety

Mapping calls and cache operations can be used concurrently. You are still responsible for:

- not mutating a source, or writing to the same destination instance or list, from other threads
  while it is being mapped;
- property getters and setters that are safe to run on thread-pool threads, since large
  collections are mapped in parallel;
- treating `MaxMappingDepth` as a process-wide setting, ideally set once at start-up.

## Limitations

- Collections with **different element types** are only partly supported
  ([#107](https://github.com/Codomycel/ValueMapper/issues/107)): `List<A>` to `List<B>` with
  object elements gives a list of `null`s; arrays and dictionaries whose element or value types
  differ (including `int[]` to `long[]`) give `null`. Map such collections with `MapList` or
  `MapToArray` and assign the result, for example in `afterMap`.
- Cycles are not detected (see [Nested objects](#nested-objects)).
- No constructor injection, so types without a parameterless constructor (such as positional
  records) cannot be destinations. No struct destinations.
- No flattening, configuration API, custom converters or conditional mapping.
- Most conversion and nested-mapping errors are swallowed and leave a default value.

## Building, testing and benchmarking

Run from the repository root. Building needs the .NET 8 SDK or later (for the benchmark
project); the tests also need the .NET 6 runtime.

```sh
dotnet build ValueMapper/ValueMapper.sln --configuration Release
dotnet test  ValueMapper/ValueMapper.sln --configuration Release

# BenchmarkDotNet suites (Release required)
dotnet run --project ValueMapper/Benchmark/Benchmark.csproj --configuration Release
# Rough stopwatch run
dotnet run --project ValueMapper/Benchmark/Benchmark.csproj --configuration Release -- quick
```

This README makes no performance comparisons; measure with your own models and hardware.

## Performance

Measured 2026-12-28 on an Intel Core Ultra 7 155H, .NET 8. Times vary by machine. Full tables, including allocations and cold start, are in [RESULTS.md](ValueMapper/Benchmark/RESULTS.md).

| Warm scenario | Manual | ValueMapper | Mapster | Mapperly |
|---|---:|---:|---:|---:|
| Flat | 9.6 ns / 72 B | 102 ns / 72 B | 11.0 ns / 72 B | 10.0 ns / 72 B |
| Nested | 36 ns / 208 B | 260 ns / 288 B | 36 ns / 208 B | 39 ns / 208 B |
| Conversions | 39 ns / 208 B | 1,642 ns / 688 B | 37 ns / 184 B | 34 ns / 184 B |
| Collections | 358 ns / 1.56 KB | 793 ns / 3.35 KB | 289 ns / 1.56 KB | 458 ns / 1.60 KB |
| Dictionaries | 769 ns / 3.67 KB | 829 ns / 3.67 KB | 2,168 ns / 6.55 KB | 771 ns / 3.67 KB |

AutoMapper is not included in the benchmark suite.

## Roadmap

Roadmap only, not yet delivered: reproducible benchmarks against other mappers,
benchmark-backed optimisations and a performance regression check in CI
([#11](https://github.com/Codomycel/ValueMapper/issues/11)).

## Contributing

1. Open or pick an [issue](https://github.com/Codomycel/ValueMapper/issues), then branch from
   `main`.
2. Keep `ValueMapperCore` free of package references and existing public signatures unchanged.
3. Add a regression test in `ValueMapper/UnitTestXUnitNet6/UnitTests.cs` for every fix.
4. Open a pull request against `main`; CI builds and runs the tests.

## License

MIT. See [LICENSE](LICENSE).

## Author

Created and maintained by **Jeevanandan J**

[LinkedIn](https://www.linkedin.com/in/jeevanandan-j-07b43b91/) |
[GitHub](https://github.com/jeevasusej) |
[jeevasusej@outlook.com](mailto:jeevasusej@outlook.com)
