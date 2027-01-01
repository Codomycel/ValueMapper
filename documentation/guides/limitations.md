# Known limitations

## Not supported

- Flattening (`Customer.Name` to `CustomerName`)
- Constructor parameters and positional records as destinations (the next, unreleased version adds
  `Create` and `CreateList` for them)
- Interfaces or abstract types as destinations, and polymorphic mapping
- A configuration API, value resolvers and conditional mapping
- `IQueryable` projection
- Trimming and Native AOT are not supported ([details](source-generator.md#limits))

## Behaviour to know about

- Identical source and destination types: `Map` and `MapList` return the source instances.
- `List<T>`, array and dictionary copies are new containers; elements of the same type are shared.
  Other collection types are shared.
- Mapping between two different enum types gives the zero value
  ([#115](https://github.com/Codomycel/ValueMapper/issues/115)).
- `GetMappingReport` can list a property as mapped although its types cannot be converted
  ([#147](https://github.com/Codomycel/ValueMapper/issues/147)).
- A struct destination is returned unpopulated.
- Property types such as `Uri`, `Version` or interfaces are not assigned from a different type.
- `MapToExistingList` appends a default object for a `null` item; `MapList` and `MapToArray` throw.
- Cycles are capped by `MaxMappingDepth`, not detected; nesting between identical types is not capped.
- Most conversion errors are not reported: the property keeps its initial value.
