# Feature comparison

Checked on 31 December 2026 against ValueMapper 1.3.0, AutoMapper 17.0.0, Mapster 10.0.16 and
Mapperly 4.3.1. Competitor entries come from their documentation (AutoMapper at tag v17.0.0,
Mapperly at tag v4.2.1, the unversioned Mapster wiki), not from testing each feature here.
Speed is measured separately in the [benchmarks](benchmarks/index.md).

**Full** · **Partial** · **Config** (needs configuration or declarations) · **Package** (separate
package or tool) · **No** · **Unverified**

| Capability | ValueMapper | AutoMapper | Mapster | Mapperly |
|---|---|---|---|---|
| Basic mapping without setup | Full | Config | Full | Config |
| Case-insensitive names | Full | Config | Config | Config |
| Nested objects | Full | Config | Full | Full |
| Lists, arrays | Full | Full | Full | Full |
| Dictionaries | Full | Unverified | Full | Full |
| Type conversions | Partial | Full | Full | Full |
| Different enum types | No | Partial | Full | Full |
| Rename and ignore | Full | Full | Full | Full |
| Flattening | No | Full | Full | Full |
| Unflattening | No | Config | Config | Config |
| Constructor mapping, records | No | Config | Config | Full |
| Custom converters or resolvers | No (afterMap) | Full | Full | Full |
| Conditional mapping | No | Full | Full | No |
| Before and after hooks | Partial (after only) | Full | Full | Partial |
| Map onto existing object | Full | Full | Full | Full |
| Circular references | Partial (depth cap) | Full | Config | Config |
| Polymorphism | No | Config | Config | Config |
| Fluent configuration | No | Full | Full | No |
| Configuration validation | Partial (report) | Config | Config | Full (build) |
| `IQueryable` projection | No | Full | Full | Full |
| Static API | Full | No | Full | Full |
| Injectable or mockable interface | No (planned) | Full | Full | Partial |
| Compile-time generation | No | Unverified | Package | Full |
| Native AOT / trimming | Unverified | Unverified | Unverified | Full |
| Parallel collection mapping built in | Full | Unverified | Unverified | Unverified |
| Runtime NuGet dependencies | None | Yes | Yes (Mapster.Core) | None (runtime asset for some features) |
| Licence | MIT | RPL-1.5 or commercial | MIT | Apache-2.0 |

## Notes

- Version 1.4.0-preview.1, a preview, adds constructor mapping for records and get-only classes
  (`Create`), and build-time generation for eligible pairs. The table describes 1.3.0. Flattening,
  projection, polymorphism, converters, Native AOT and trimming remain gaps.
  Checked on 2 January 2027 by this repository's tests and package checks. In measurements of that
  version, the first use of a nested object and mapping an order with its child lines are still
  slower than Mapperly, and object graphs are several times slower than the other libraries'
  build-time mappers.

- ValueMapper's scope is deliberately small. If you need flattening, projection, constructor
  mapping or custom converters, one of the other libraries fits better.
- AutoMapper 15 and later has a free community licence with eligibility limits; check
  [its terms](https://automapper.io/).
- "Partial" conversions for ValueMapper: numbers, strings, enums, `Guid`, `TimeSpan` and nullables.
