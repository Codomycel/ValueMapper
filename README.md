# ValueMapper

[![NuGet](https://img.shields.io/nuget/v/ValueMapper.svg)](https://www.nuget.org/packages/ValueMapper)

Copy data between .NET objects, such as entities and DTOs, without writing the copying code.

- **No configuration.** One static call; properties match by name.
- **No dependencies.** Only the .NET base library.
- **Compiled mappings**, built on first use and cached. Safe to call from any thread.
- **Copies collections and dictionaries** and converts enums, text, numbers, `Guid` and `TimeSpan`.

```shell
dotnet add package ValueMapper
```

Targets .NET 6; tested on .NET 6, 8 and 10. MIT licence.

## Quick start

```csharp
using ValueMapperUtility;

CustomerDto dto = ValueMapper.Map<Customer, CustomerDto>(customer);
List<CustomerDto> list = ValueMapper.MapList<Customer, CustomerDto>(customers);
ValueMapper.MapToExisting<UpdateRequest, Customer>(request, customer);
```

Rename or skip properties on the destination type:

```csharp
using ValueMapperUtility.Attribute;

public class CustomerDto
{
    [ValueMapperMapping("FullName")] public string Name { get; set; } = "";
    [ValueMapperIgnore]              public string Secret { get; set; } = "";
}
```

The destination needs a public parameterless constructor. Identical source and destination types
are not copied: you get the same instance back.

## Documentation

**<https://codomycel.github.io/ValueMapper/>**

[Getting started](https://codomycel.github.io/ValueMapper/guides/getting-started.html) ·
[API guide](https://codomycel.github.io/ValueMapper/api-guide/index.html) ·
[Examples](https://codomycel.github.io/ValueMapper/guides/recipes.html) ·
[Upgrading](https://codomycel.github.io/ValueMapper/guides/upgrading.html) ·
[Limitations](https://codomycel.github.io/ValueMapper/guides/limitations.html)

> **Upgrading from 1.2.7?** Your code compiles unchanged, but some results differ: for example,
> dictionaries and arrays are now copied instead of shared. Read the upgrade guide first.

## Comparison

| | ValueMapper | AutoMapper | Mapster | Mapperly |
|---|---|---|---|---|
| Works without configuration | Yes | No | Yes | No |
| Runtime dependencies | None | Several | Mapster.Core | None |
| Flattening, projection, converters | No | Yes | Yes | Yes |
| Constructor and record mapping | No | Configured | Configured | Yes |
| Compile-time generation | No | Unverified | Separate tool | Yes |
| Licence | MIT | RPL-1.5 or commercial | MIT | Apache-2.0 |

[Full feature comparison](https://codomycel.github.io/ValueMapper/feature-comparison.html)

## Performance

Measured on one machine with AutoMapper 17.0.0, Mapster 10.0.16 and Mapperly 4.3.1, three full
runs each. [Summary](https://codomycel.github.io/ValueMapper/benchmarks/summary.html) ·
[Technical report](https://codomycel.github.io/ValueMapper/benchmarks/technical.html)

<!-- perf:start -->
ValueMapper is the fastest of the four libraries in 1 of 16 scenarios and joint fastest in 6. It is second in 4, third in 4 and fourth in 1.

| Scenario | ValueMapper | AutoMapper | Mapster | Mapperly | Hand-written | ValueMapper rank |
|---|---|---|---|---|---|---|
| Simple object | 11.0 ns | 58.2 ns | 10.5 ns | 10.0 ns | 10.1 ns | joint 1st |
| Nested objects | 37.8 ns | 86.4 ns | 32.6 ns | 34.9 ns | 34.4 ns | 3rd |
| Order with lines | 178.1 ns | 252.4 ns | 134.0 ns | 146.9 ns | 126.4 ns | 3rd |
| Bulk: 10,000 objects | 121.8 µs | 517.5 µs | 141.1 µs | 149.2 µs | 142.0 µs | 1st |
| First use: simple object | 23.3 ms | 93.0 ms | 68.3 ms | 416.8 µs | 408.9 µs | 2nd |

### 1.3.0 compared with 1.2.7

Against 1.2.7, 1.3.0 is faster in 10 of 12 comparable scenarios, slower in 1 and unchanged in 1.

| Scenario | 1.2.7 | 1.3.0 | Change |
|---|---|---|---|
| Simple object | 87.0 ns | 11.0 ns | 7.9× faster |
| Renamed and ignored properties | 47.3 ns | 12.2 ns | 3.9× faster |
| Nullable values | not comparable | 6.68 ns | newly correct |
| Nested objects | 222.6 ns | 37.8 ns | 5.9× faster |
| Deeply nested objects | 414.5 ns | 60.6 ns | 6.8× faster |
| Order with lines | not comparable | 178.1 ns | newly correct |
| Collections | not comparable | 341.0 ns | newly correct |
| Array of objects * | 8.58 µs | 1.49 µs | 5.8× faster |
| Dictionaries * | 54.6 ns | 754.2 ns | 13.8× slower |
| Type conversions | not comparable | 34.7 ns | newly correct |
| Bulk: 100 objects | 8.04 µs | 1.25 µs | 6.4× faster |
| Bulk: 1,000 objects | 31.5 µs | 12.2 µs | 2.6× faster |
| Bulk: 10,000 objects | 273.0 µs | 121.8 µs | 2.2× faster |
| Concurrent use | 16.6 ns | 9.03 ns | 1.8× faster |
| First use: simple object | 26.7 ms | 23.3 ms | 1.1× faster |
| First use: nested object | 26.1 ms | 25.6 ms | no clear change |

- Collections: 1.2.7 returns a wrong result (converted list left null).
- Type conversions: 1.2.7 returns a wrong result (several values left empty).
- Nullable values: 1.2.7 returns a wrong result (every value null).
- Order with lines: 1.2.7 returns a wrong result (status and order lines not copied).
- Dictionaries (*): 1.2.7 did not copy: it shared the source dictionaries, so it did less work.
- Array of objects (*): 1.2.7 has no MapToArray; MapList(...).ToArray() was measured.

<!-- perf:end -->

## Source generator (in development)

The main branch includes a source generator that creates mappings at build time for the pairs it
can reproduce exactly; everything else is mapped at run time, as before. No code changes are
needed, and `<ValueMapperGeneration>false</ValueMapperGeneration>` switches it off. It is not
part of any published release yet.

## Building

```shell
dotnet test ValueMapper/ValueMapper.sln -c Release       # tests (.NET 6, 8, 10)
dotnet run --project ValueMapper/Examples                # check documentation examples
dotnet tool restore && dotnet docfx documentation/docfx.json --serve
```

Benchmarks: [ValueMapper/Benchmark](ValueMapper/Benchmark/README.md).

## Contributing

Issues and pull requests are welcome. Plans are tracked in
[issue #11](https://github.com/Codomycel/ValueMapper/issues/11).

## Licence

[MIT](LICENSE). Created by Jeevanandan J.
