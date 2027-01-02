# Release notes: 1.4.0-preview.1

See the [preview release checklist](preview-release-checklist.md). The text below is for the release
page.

---

This is a preview of 1.4.0. The stable release remains 1.3.0.

```shell
dotnet add package ValueMapper --version 1.4.0-preview.1
```

## Added

- **Source generator.** The package now generates mapping code while your application builds, for
  the pairs it can map exactly as the runtime engine does. All other pairs keep using the runtime
  engine. Set `<ValueMapperGeneration>false</ValueMapperGeneration>` to turn it off.
- **`Create` and `CreateList`** map into records and get-only classes through their constructors.
- **`GetCreationReport`** shows how such a destination would be filled.

## Upgrading from 1.3.0

Existing code compiles and behaves the same. Rebuild to use the generator. See the
[upgrade guide](https://codomycel.github.io/ValueMapper/guides/upgrading.html).

## Performance

Measured on one machine, .NET 8; see the
[benchmarks](https://codomycel.github.io/ValueMapper/benchmarks/summary.html).

- The first call for a simple or nested object with generated mapping takes under a millisecond,
  against about 25 ms in 1.3.0.
- Against the fastest of Mapperly, Mapster and AutoMapper in each of 22 scenarios, generated mapping
  is faster in 3, equivalent in 1, slower in 10 and not conclusively different in 8. The performance
  targets for the stable release are not met yet.

## Known gaps

- Lists of objects with nested members take about 8 to 13 times as long as the fastest library,
  because an object used twice in the source stays one object in the copy
  ([#333](https://github.com/Codomycel/ValueMapper/issues/333)).
- An order with child lines takes about 1.7 times as long as with Mapster's build-time mapper.
- Memory: `MapList` of 100 to 10,000 objects allocates about 10-20% more than the leanest other
  library, and a graph of 1,000 orders about 2.3 times as much.
- Trimming and Native AOT are not supported.
- Other limits are listed under
  [known limitations](https://codomycel.github.io/ValueMapper/guides/limitations.html).
