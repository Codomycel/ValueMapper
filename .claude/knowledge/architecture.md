# ValueMapper — Architecture

**Assessed commit**: `c0ea867`
**Source files**: `ValueMapper/ValueMapperCore/ValueMapper.cs`, `DirectMapping.cs` (public API list: see `CLAUDE.md`)

## Execution flow

```
Map<TSrc,TDst>(source, ignored)
  null guard -> ArgumentNullException
  same type and no ignored set -> return source (reference fast path)
  no ignored set and a current second-tier delegate -> return it (one static read)
  StaticMapper<TSrc,TDst>.GetMap()      cached Action<TSrc,TDst,ISet<string>?>
  CountUse(); new TDst(); action(source, dest, ignored)
    one compiled expression tree per pair; for each destination property:
      skip if the name is in the ignored set
      HasValue false (null T? into non-nullable) -> destination left untouched
      try { dest.P = read / convert / copy / deep-map } catch -> property left as constructed
      ArgumentException propagates, except for non-nullable enum/struct destinations
      converted from a non-string source
```

## Constructor destinations (`Constructed.cs`, unreleased)

`Create`/`CreateList` plan once per pair: a parameterless destination delegates to `Map`/`MapList`;
otherwise one compiled `Func` converts arguments with `BuildAssignment`, calls the chosen
constructor and assigns the remaining properties. Runtime only; the generator does not see these calls.

## Building a map (`BuildMap`)

Writable destination properties minus `[ValueMapperIgnore]`, readable source properties,
indexers excluded. Source resolution: attribute on destination, else case-insensitive name,
else attribute on a source property. Then, in order:

1. `BuildAssignment` emits one guarded statement per property (no run-time type dispatch, no
   `DynamicInvoke`; see #116).
2. Both collections (`BuildCollectionCopy`): `List<>` via `CopyList` or
   `CopyListWithConvert`; `Dictionary<,>`/`IDictionary<,>` via `CopyDictionary`; arrays via
   `CopyArray`; anything else is a reference copy.
3. Both complex (`IsComplexType`: class with parameterless ctor and properties): same type uses
   `MapComplexSameType`; different types use `MapNested`, which calls `Map<,>` under the
   `MaxMappingDepth` guard (`[ThreadStatic]` counter). Both are called directly by the
   compiled tree (#117).
4. Otherwise a direct assignment, converted by `Converter<S,D>` (`BuildConverter`): identity,
   nullable destination, nullable source (`BuildFromNullableConverter`), enum, Guid and
   TimeSpan with string, numeric/string (compiled
   `Convert.ToXxx`), then `Convert.ChangeType`.

## Second tier (`DirectMapping.cs`, #126)

After 32 uses `BuildDirect` compiles `Func<TSrc,TDst>`: inlined constructor, unguarded
auto-property copies, never-failing conversions written out, acyclic nested objects inlined.
It must give the same results and exceptions as `BuildMap`; **change both together**.
Eligible only when no user code but constructors can run inside (auto-properties, conversions
between built-in values), with no cycles, abstract or struct destination, and at most 16 objects /
256 properties. Nested differing types still count towards `MaxMappingDepth`. Test any change
by mapping a pair more than 32 times and comparing with the first result.

Guards and depth counting are dropped around a subtree only if every constructor in it is inert
(`InertConstructor`: constants, framework collections and other inert objects, no static
constructor) and nothing in it can throw: no `BuildAssignment` statement and no collection.

Collections (#140, #144): built-in-value collections reuse the `BuildMap` statement (lossless list
widening is a compiled loop); `List<A>` to `List<B>` of flat objects is a compiled loop (#150),
only at the root of an operation. Not eligible: a destination element type that is also an ancestor, the
same element type in two lists, object lists inside elements, object arrays and dictionaries.
`List<T>` subclasses take the first-tier copy. Review traps: compile recursion on self-referencing
element types, custom enumerators, and state changed by element constructors.

## Generated mappings (epic #166, not yet published)

`ValueMapper.Generator` registers a `Func<TSrc,TDst>` per eligible pair through
`CompilerServices.GeneratedMappings`. `StaticMapper<,>` installs it in the second-tier slot and
builds the first tier only if a call needs the runtime. Rules: `design/mapping-semantics.md`,
decisions: `design/generator-architecture.md`.

| API | Path for a registered pair |
|-----|----------------------------|
| `Map`, `TryMap`, `Map` with `afterMap` | generated |
| `MapList`, `MapToArray`, `MapToExistingList` | generated; flat pairs run as one loop with the runtime's parallel thresholds |
| `MapToExistingList` of a `List<T>`, flat pair | generated loop (`RegisterList`), so no delegate call per item |
| List property of flat objects on the root | generated element constructor, library loop (`MapElements`); a list subclass and calls inside a tracked mapping use the runtime |
| Nested objects and collection elements of runtime mappings | generated for that pair |
| `PreWarmMapping` | nothing is compiled |

Registrations are deferred: the module initializer calls `RegisterLater`, and the first
`StaticMapper<,>` to need a mapping runs them. Intercepted `Map` calls never run them.
| Any call with an ignored set, `MapToExisting` | runtime (first tier built on first such call) |

A hot runtime graph (second tier) inlines its own copy of nested pairs rather than calling their
registrations; the two are equivalent by contract. An exception from a generated mapping is never
retried through the runtime.

Nested objects are generated only for acyclic graphs of auto-properties whose nested constructors
cannot run user code. `RegisterNested` records the depth; the runtime, and intercepted calls through
`GeneratedMappings.CanInline`, use the generated code only where the runtime's own second tier could
(not under a collection element, within `MaxMappingDepth`). Depth state lives in `Nesting.cs`, apart
from `ValueMapper`, so that asking does not initialise the mapper. `ValueMapper.Generator.Interceptors`
is the Roslyn 4.12 build that also intercepts `Map` calls.

Arrays, lists and dictionaries of built-in values are copied by generated code on the root object,
each under its own guard as on the runtime; `RegisterWithCollections` tells the runtime that
enumeration may run user code. Lists of flat objects on the root are generated too (see the table).

Conversions generated: numeric widening, text to number, number and enum to text, `Guid` and
`TimeSpan` to text. Anything not listed in `Analysis.cs` falls back to the runtime.

The generator ships inside the `ValueMapper` package (both analyzer builds, `buildTransitive`
props); `ValueMapperGeneration=false` turns it off. No published release contains it yet.

## Caches

| Cache | Invalidation |
|-------|--------------|
| `StaticMapper<S,D>.Map` (volatile) | `Clear<S,D>()` flag or `ClearCaches()` version bump; rebuilt on next `GetMap()` under a lock |
| `Converter<S,D>.Convert` | Never |
| `_propertyCache`, `_typeIgnoredCache` | `ClearCaches()` |

## Collections

`MapList` and `MapToArray` use `Parallel.For` from 200 items (max 8 threads) and rethrow the
first inner exception instead of `AggregateException`. Both reject null items (`MapToArray` keeps
them for identical types with no ignore set). `MapToExistingList` is sequential. `MapList` stays
sequential below 1500 items when the hot pair is flat and `RunsNoUserCode`: the compiled loop is
faster there (13.8 vs 11.4 µs at 1,000) and no code of the user's can observe the thread.
The `afterMap` overload of `MapList` invokes callbacks sequentially after mapping.
Behavioural limits are listed in `known-issues.md`.

## Performance history (#11)

Done: compiled per-pair delegate (#116), direct nested calls (#117), presized collection
copies (#122), single ignored-set branch (#124), hot mapper for collection pairs (#140), direct
delegate calls in list loops (#143), inlined list widening (#144), compiled bulk and element
loops (#149, #150), inline enum names and number parsing (#151), inert constructors. Numbers: `documentation/benchmarks/technical.md`.

Tried and rejected:
- Reading element lists through `CollectionsMarshal.AsSpan` in shared generic code: much slower.
- Removing per-property `try` regions from the existing delegate alone: no measurable gain.
- Judge a single benchmark run cautiously: one flat run read 38 ns against 26 ns twice.
- The first cold-start process after a build is an outlier (about 130 ms); compare medians.
- Conversions scenario and `Map` overhead: most of the gap was shared-generic static lookups;
  keeping `Map` small and `AggressiveInlining` removed it (#127). Keep it inlinable.
- Compiled constructor guard: no measurable cost, kept.
- Inlining the per-item `CreateMapped` helper gained nothing while every item still did shared
  generic lookups; calling the cached delegate from the loop did (#143).
- Never write a field shared by parallel workers on every item: it made `MapList` of 1,000 items
  several times slower through cache-line contention.

Open: #128 collections, #129 object lists, #130 conversions, #131 cold start.

Measured results for the current release: `documentation/benchmarks/`.
