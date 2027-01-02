---
name: mapping-implementation
description: Use when fixing a bug or adding a feature in the ValueMapper C# library (mapping, converters, collections, attributes, caching, public API).
---

# Mapping implementation

Read `.claude/knowledge/architecture.md`; code is in `ValueMapper/ValueMapperCore/` (`ValueMapper.cs`, `DirectMapping.cs`).

## Before writing code

Confirm the work is not already in `main`: `git fetch origin`,
`git log origin/main --oneline --grep <keyword>`, search the source and test names, and check
the "Resolved" table in `.claude/knowledge/known-issues.md`.

## Where to change

| Change | Method |
|--------|--------|
| New type conversion | `BuildConverter` (before the numeric and `Convert.ChangeType` fallbacks); also exclude value types from `IsComplexType` |
| Collection shape | `BuildCollectionCopy` and its `Copy*` helpers |
| Nested objects | `BuildAssignment`, `MapNested`, `MapComplexSameType`, and `BuildDirectObject` |
| Property matching or attributes | `FindSourceProperty` (mapping) and `GetMappingReport` (duplicates it) |
| What one property does | `BuildAssignment`; check `BuildDirectObject` and `InlineConversion` still agree |

## Source generator

A runtime behaviour change needs the matching check in `ValueMapper.Generator/Analysis.cs` and
`Emitter.cs`: generate only what behaves the same, otherwise fall back. Change both engines together:
add a case to the generated conformance projects. `GeneratedMappings` is public: add members, never change them.

## Constraints

See "Coding conventions" in `CLAUDE.md`. Also update `ValueMapperCore/README.md` and the API
list in `CLAUDE.md` when the public surface changes.

## Known failure patterns

- Hot pairs run different code after 32 uses. A test that maps a pair once does not cover it.
- Failures are swallowed per property, so a broken mapping looks like a default value. Assert real values.
- A new API that loops over items must decide on null items (`MapList` throws) and on the
  parallel threshold.

Validate with the `testing-benchmarking` skill.
