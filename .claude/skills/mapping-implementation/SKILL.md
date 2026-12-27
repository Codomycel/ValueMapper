---
name: mapping-implementation
description: Use when fixing a bug or adding a feature in the ValueMapper C# library (mapping, converters, collections, attributes, caching, public API).
---

# Mapping implementation

Read `.claude/knowledge/architecture.md`; all code is in `ValueMapper/ValueMapperCore/ValueMapper.cs`.

## Before writing code

Confirm the work is not already in `main`: `git fetch origin`,
`git log origin/main --oneline --grep <keyword>`, search the source and test names, and check
the "Resolved" table in `.claude/knowledge/known-issues.md`.

## Where to change

| Change | Method |
|--------|--------|
| New type conversion | `BuildConverter` (before the numeric and `Convert.ChangeType` fallbacks); also exclude value types from `IsComplexType` |
| Collection shape | `CreateCollectionMapping` and its `Copy*` helpers |
| Nested objects | `CreateDeepMapping`, `MapComplexSameType` |
| Property matching or attributes | `BuildMap` and `GetMappingReport` (they duplicate the logic; change both) |
| Delegate dispatch | `InvokeMapping`, `InvokeMappingObject`, `InvokeMappingNullable` |

## Constraints

See "Coding conventions" in `CLAUDE.md`. Also update `ValueMapperCore/README.md` and the API
list in `CLAUDE.md` when the public surface changes.

## Known failure patterns

- Delegates are typed exactly (`Func<TSrc,T>`); casting to `Func<TSrc,object>` for a value type
  throws, the catch swallows it, and the property silently stays default. Assert real values.
- `CreateDeepMapping` picks `Map` by name, two generic arguments and two parameters. A new
  `Map` overload with that shape would break it.
- A new API that loops over items must decide on null items (`MapList` throws) and on the
  parallel threshold.

Validate with the `testing-benchmarking` skill.
