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

Preview with the [source generator](https://codomycel.github.io/ValueMapper/guides/source-generator.html):
`dotnet add package ValueMapper --version 1.4.0-preview.1`.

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

Measured on one machine with AutoMapper 17.0.0, Mapster 10.0.16 and Mapperly 4.3.1, three to five
rounds each. [Summary](https://codomycel.github.io/ValueMapper/benchmarks/summary.html) ·
[Technical report](https://codomycel.github.io/ValueMapper/benchmarks/technical.html)

<!-- perf:start -->
"1.4 preview" is version 1.4.0-preview.1: "generated" uses its source generator, "runtime" does not. 1.3.0, the stable package, and 1.2.7 have no source generator.

Against the fastest other library in each of 22 scenarios, ValueMapper's generated mapping is faster in 3, equivalent in 1, slower in 10 and not conclusively different in 8.

Memory: generated mapping allocates no more than the leanest other library in 14 of 18 scenarios; more in Object graph: 1,000 orders (1.99 MB against 859.5 KB), Bulk: 100 objects (8.7 KB against 7.9 KB), Bulk: 1,000 objects (86.1 KB against 78.2 KB), Bulk: 10,000 objects (940.6 KB against 781.3 KB).

| Scenario | ValueMapper 1.4 preview generated | ValueMapper 1.4 preview runtime | Mapperly | Mapster build-time | Mapster | AutoMapper | ValueMapper 1.2.7 | ValueMapper 1.3.0 | Hand-written |
|---|---|---|---|---|---|---|---|---|---|
| Simple object | 9.21 ns | 10.6 ns | 10.5 ns | 10.7 ns | 10.8 ns | 59.4 ns | 90.4 ns | 11.5 ns | 10.0 ns |
| Nested objects | 38.1 ns | 40.7 ns | 37.1 ns | 34.5 ns | 35.4 ns | 94.2 ns | 233.9 ns | 39.9 ns | 34.1 ns |
| Order with lines | 200.4 ns | 184.4 ns | 160.0 ns | 120.1 ns | 149.4 ns | 285.7 ns | – | – | 156.4 ns |
| Bulk: 10,000 objects | 114.7 µs | 118.7 µs | 140.6 µs | 129.8 µs | 152.9 µs | 798.3 µs | 263.2 µs | 111.1 µs | 129.8 µs |
| First use: simple object | 479.5 µs | 24.6 ms | 425.2 µs | 587.2 µs | 66.7 ms | 103.4 ms | 29.5 ms | 24.4 ms | 428.6 µs |

### Compared with 1.2.7

Against 1.2.7, the generated mapping is faster in 14 of 15 comparable scenarios, slower in 1 and not clearly different in 0.

| Scenario | 1.2.7 | 1.3.0 | New, runtime | New, generated | Generated against 1.2.7 |
|---|---|---|---|---|---|
| Simple object | 90.4 ns | 11.5 ns | 10.6 ns | 9.21 ns | 9.8× faster |
| Renamed and ignored properties | 51.2 ns | 11.8 ns | 12.4 ns | 10.4 ns | 4.9× faster |
| Nullable values | not comparable | – | 6.77 ns | 5.55 ns | newly correct |
| Nested objects | 233.9 ns | 39.9 ns | 40.7 ns | 38.1 ns | 6.1× faster |
| Deeply nested objects | 465.7 ns | 61.2 ns | 69.6 ns | 58.0 ns | 8.0× faster |
| Order with lines | not comparable | – | 184.4 ns | 200.4 ns | newly correct |
| Object graph: 10 orders | not comparable | 11.1 µs | 9.95 µs | 10.8 µs | newly correct |
| Object graph: 100 orders | not comparable | 137.4 µs | 106.5 µs | 105.1 µs | newly correct |
| Object graph: 1,000 orders | not comparable | 1.87 ms | 2.18 ms | 2.17 ms | newly correct |
| Collections | not comparable | – | 379.1 ns | 273.4 ns | newly correct |
| Array of objects * | 8.67 µs | 1.27 µs | 1.25 µs | 1.18 µs | 7.4× faster |
| Dictionaries * | 63.2 ns | 758.0 ns | 813.5 ns | 806.0 ns | 12.8× slower |
| Type conversions | not comparable | – | 34.4 ns | 33.1 ns | newly correct |
| Bulk: 100 objects | 8.86 µs | 1.20 µs | 1.38 µs | 1.33 µs | 6.6× faster |
| Bulk: 1,000 objects | 31.1 µs | 12.0 µs | 12.9 µs | 11.9 µs | 2.6× faster |
| Bulk: 10,000 objects | 263.2 µs | 111.1 µs | 118.7 µs | 114.7 µs | 2.3× faster |
| Concurrent use | 19.0 ns | 5.47 ns | 5.89 ns | 5.38 ns | 3.5× faster |
| First use: simple object | 29.5 ms | 24.4 ms | 24.6 ms | 479.5 µs | 61.6× faster |
| First use: nested object | 28.0 ms | 28.5 ms | 27.1 ms | 586.0 µs | 47.7× faster |
| Concurrent use: nested | 51.7 ns | 15.8 ns | 16.8 ns | 17.1 ns | 3.0× faster |
| First use: renamed and ignored | 24.7 ms | 23.4 ms | 25.9 ms | 350.9 µs | 70.5× faster |
| First use: all cores at once | 44.1 ms | 40.4 ms | 47.4 ms | 10.9 ms | 4.0× faster |

- Object graph: 10 orders: 1.2.7 returns a wrong result (no orders copied).
- Object graph: 100 orders: 1.2.7 returns a wrong result (no orders copied).
- Object graph: 1,000 orders: 1.2.7 returns a wrong result (no orders copied).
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
