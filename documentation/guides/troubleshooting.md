# Troubleshooting

| Symptom | Likely cause | What to do |
|---|---|---|
| A property is empty | No source property with that name, or the types cannot be converted | Run `GetMappingReport`; add `[ValueMapperMapping]` or assign it in `afterMap` |
| Compile error "must be a non-abstract type with a public parameterless constructor" | The destination has no such constructor (records with positional parameters) | Use a class with settable properties |
| Changing the copy changes the original | Source and destination are the same type, or list elements share a type | Map to a distinct DTO type |
| `ArgumentException` while mapping | Text does not name a value of the destination enum | Validate the input or use `TryMap` |
| `ArgumentNullException` naming an index | A list contains `null` | Filter nulls first |
| Deep levels are `null` | `MaxMappingDepth` reached | Raise it at start-up |
| The first call is slow | The mapping is compiled on first use | `PreWarmMapping` at start-up |
| An enum comes out as the first value | Mapping between two different enum types is not supported | Map it in `afterMap` |
| `GetMappingReport` says mapped but the value is missing | The report matches names, not types | Check the property types |
