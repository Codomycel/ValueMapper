# Upgrading

## From 1.3.0 to the next version (not released)

Code written for 1.3.0 compiles and behaves the same; this is checked by a project compiled against
1.3.0 and by package validation. Rebuild to use the [source generator](source-generator.md), or set
`<ValueMapperGeneration>false</ValueMapperGeneration>` to keep only the runtime engine. Removing the
package needs no other change than removing your `ValueMapper` calls. New: `Create`, `CreateList`
and `GetCreationReport`.

## From 1.2.9

No method signature changed. 1.3.0 is mainly faster and adds XML documentation.

## From 1.2.7 or earlier

Code written for 1.2.7 compiles unchanged, but **some results are different**. Check these before upgrading.

| Case | 1.2.7 | 1.3.0 |
|---|---|---|
| `Dictionary` property | same instance as the source | a copy |
| `int[]` and similar array property | same instance as the source | a copy |
| `null` `List<string>` property | empty list | `null` |
| List or array of objects mapped to another element type | `null` or empty | mapped |
| `List<int>` to `List<long>` | `null` | mapped |
| `int?` to `int?` and other nullable properties | `null` | copied |
| `int` to `int?` | `null` | copied |
| Enum property of the same enum type inside a mapped object | default value | copied |
| `int` to enum | zero value | converted |
| `Guid` to `string`, `TimeSpan` to `string` | `null` | formatted |
| `string` to `Guid` | `Guid.Empty` | parsed |
| `MapList` over a list containing `null` | a default object | `ArgumentNullException` |
| Object that refers to itself | stack overflow | cut off at `MaxMappingDepth` |

Things to check in your code:

- Code that changed a source dictionary or array **through the destination** no longer affects the source.
- Code that relied on an empty list for a `null` source list needs `?? new()`.
- Lists passed to `MapList` must not contain `null`.

## New since 1.2.7

`TryMap`, `MapToExisting`, `MapToExistingList`, `MapToArray`, the `afterMap` overloads,
`GetMappingReport` and `MaxMappingDepth`.
