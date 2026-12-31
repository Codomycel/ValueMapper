# Mapping semantics

Normative. The runtime engine defines behaviour (ADR-6); both engines are tested against these
rules. Each rule has an ID that the conformance suite names.

"Pair" means `(TSource, TDestination)` as **declared** at the call; runtime types of values are not
consulted.

## 1. Member matching (SG-201)

| ID | Rule |
|----|------|
| M1 | Only public instance properties without index parameters take part. Fields never do. |
| M2 | A source property needs a getter; a destination property needs a setter. Either accessor may be non-public if the property is public. |
| M3 | Every setter shape is written, including private, protected, internal and `init`, on new and existing destinations. |
| M4 | Source resolution: `[ValueMapperMapping]` on the destination (only that name is tried), else the same name ignoring case, else a source property whose own attribute names the destination. |
| M5 | `[ValueMapperIgnore]` on a destination property, inherited ones included, always excludes it. |
| M6 | A per-call ignored set excludes destination names using the set's own comparer. |
| M7 | Inherited class properties take part. Properties an interface source inherits from another interface do not. |
| M8 | Two readable source properties equal ignoring case, including one hidden with `new` under another type, make the pair fail with `TypeInitializationException`. |

## 2. Conversions, nulls and exceptions (SG-202)

| Source to destination | Result | Null source value | Failure |
|---|---|---|---|
| Same type (value, `string`, `object`) | copy | copied | - |
| Numeric/string to numeric/string | `Convert.ToXxx`, current culture | `null` string: the converter's default | the destination's default is written |
| `T` to `T?` | wrapped | `null` | - |
| `T?` to non-nullable | converted | destination untouched | property keeps its value |
| String to enum | name, ignoring case; empty gives the zero value | zero value | `ArgumentException` propagates |
| Numeric to enum | by value | default | property keeps its value |
| Enum to string | `ToString()` | default | - |
| Enum to a different enum | zero value (#115) | default | - |
| String to `Guid` / `TimeSpan` | `TryParse`, else empty / zero | empty / zero | - |
| `Guid` / `TimeSpan` to string | `ToString()` | default | - |
| Other value destinations | `Convert.ChangeType` | default | the destination's default is written |
| Other reference destinations (`Uri`, `Version`, interfaces, no parameterless constructor) | never assigned, also from the same type | - | - |

| ID | Rule |
|----|------|
| C1 | A failing getter, setter or throwing converter affects only its property, which keeps its value. |
| C2 | `ArgumentException` propagates from a property, except when the destination is a non-nullable enum or struct fed from a non-string. |
| C3 | A null `source` argument throws `ArgumentNullException`. |
| C4 | A throwing destination constructor surfaces as `TargetInvocationException`. |
| C5 | `TryMap` returns `false` for any exception except `OutOfMemoryException`. |
| C6 | A struct destination is returned unpopulated. |

**Enum to enum (#115)**: unchanged during the source generator work, so parity is judged against the
zero value and the generator leaves such pairs to the runtime. Changing it is a separate decision.

## 3. Nested objects, collections and dictionaries (SG-203)

| ID | Rule |
|----|------|
| N1 | A nested mappable class is deep-mapped, also between identical types. A null source gives `null`. |
| N2 | A failure while building or filling a nested object leaves that property `null`. |
| N3 | `List<T>` and arrays become new containers. Elements of the same type are shared; other elements are converted or deep-mapped, and null elements stay null. |
| N4 | A null source collection gives `null` for equal element types, an **empty list** for a list with converted elements, and `null` for arrays and dictionaries. |
| N5 | `Dictionary<,>` and `IDictionary<,>` destinations get a new dictionary. Keys that collide or become null after conversion leave the property `null`. |
| N6 | Any other collection destination receives the source reference. |
| N7 | A source list subclass keeps its own enumeration. |

## 4. References, depth and existing objects (SG-204)

| ID | Rule | Needs runtime state |
|----|------|---------------------|
| R1 | Identical types with nothing ignored: `Map` and `MapList` return the source instances; `MapToArray` and `MapToExistingList` copy. | no |
| R2 | Nesting between differing types beyond `MaxMappingDepth` gives `null`; the limit is read on each use. Identical-type nesting is not limited. | yes |
| R3 | Under a collection element, a source already being mapped to the same type resolves to `null`. | yes |
| R4 | Within one root call, an element source seen before maps to the same destination instance. | yes, across graphs |
| R5 | `MapToExisting` writes mapped properties only, onto the given instance. | no |
| R6 | `MapToExistingList` appends; a null item appends a default object. `MapList` and `MapToArray` throw with the item index, except `MapToArray` with identical types. | no |
| R7 | From 200 items `MapList` and `MapToArray` may run in parallel; the first exception is rethrown unwrapped. | no |
| R8 | `Clear` and `ClearCaches` make the next use rebuild. | yes |

**Forces runtime fallback**: cycles in the type graph (R2, R3); element graphs that need more than
one list-local instance table (R4); depth or element context at the time of the call, decided per
call by the runtime; any member the generated code cannot legally access (M2, M3); user code other
than constructors inside a nested graph.
