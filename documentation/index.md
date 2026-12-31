---
title: ValueMapper documentation
---

# ValueMapper

ValueMapper copies data from one .NET object to another: entities to DTOs, requests to models,
models to responses. There is nothing to configure and no dependency to add.

```shell
dotnet add package ValueMapper
```

```csharp
using ValueMapperUtility;

var dto = ValueMapper.Map<Customer, CustomerDto>(customer);
```

- [Getting started](guides/getting-started.md)
- [API guide](api-guide/index.md) — every method with examples
- [API reference](api/ValueMapperUtility.yml)
- [Upgrading from 1.2.x](guides/upgrading.md) — some results changed
- [Feature comparison](feature-comparison.md)
- [Benchmarks](benchmarks/index.md)
- [Known limitations](guides/limitations.md)
