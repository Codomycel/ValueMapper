# Source generator: architecture decision records

**Status: Accepted** by the maintainer (gate SG-112, #186). Research records: the comments on
#175-#185, #193 and #194.

## Conditions of acceptance

1. Registration is the foundation. Interceptors and other compile-time strategies stay under
   evaluation wherever they offer a measurable benefit.
2. The generator ships inside the `ValueMapper` package: no mandatory configuration, no core runtime
   dependency, existing compatibility, and an optional runtime-only mode.
3. A generated mapping is used only when it behaves identically; otherwise the runtime engine runs.
   Wider coverage is pursued through the feature-parity tickets.
4. Registration cost, application startup, first mapping, warm mapping, allocations, build overhead
   and scalability are all measured. Cold-start cost must not simply move into application startup.
5. The approved performance targets stand. Prototype figures are not performance evidence.
6. Defects found on the way are recorded in `known-issues.md` and the board, without duplicates.

## Evidence

One Windows 11 machine, flat four-property pair. Cold-start baseline: BenchmarkDotNet, .NET 8,
15 launches. Prototype: stopwatch, median of 15 processes, warm figure best of 30 runs of one
million calls. The prototype figures choose between designs; they are not release benchmarks.

| Path | First call | Warm call |
|---|---|---|
| Runtime engine (BenchmarkDotNet) | 23.7 ms (Mapperly 0.44 ms) | see `documentation/benchmarks/` |
| Prototype: runtime engine | 31 ms | 6.2-6.7 ns |
| Prototype: generated, registered by module initializer | 9.8 ms | 7.3-7.9 ns |
| Prototype: generated, interceptor | 2.3 ms | 5.1 ns |

Not yet prototyped: nested objects, collections, a real NuGet package, multi-project solutions.

## ADR-1 Invocation

**Options**: module-initializer registration; interceptors; generated extension or partial methods.

**Decision**: registration is the foundation. The generator registers a `Func<TSource,TDestination>`
for a pair, and the runtime installs it in the existing second-tier slot, so the public call sites
and the warm path stay as they are. Interceptors are a later, optional layer for flat direct calls,
decided at a performance checkpoint.

**Why**: registration also serves collection APIs and generic callers, and needs only C# 9.
Interceptors are stable only from SDK 9.0.2xx and cannot specialise an open generic caller.
Extension or partial methods need consumer code changes.

**Startup**: registration runs in a module initializer, so it must only store delegates: no
reflection, no compilation, no per-pair work beyond the assignment. SG-603 measures startup and
first call together, and registration with many pairs.

**Consequences**: one additive, editor-hidden public registration type. The registered delegate is
currently up to about 1 ns slower than the runtime's own delegate in the prototype; closing that is
required work for phase 6.

**Reverse if**: the gap cannot be closed, or interceptors become the only way to meet the target.

### Amendment at performance checkpoint 1: interceptors adopted (#282)

Registered pairs were still 9-20% slower than Mapperly when warm and 5 times slower on the first
call, which meets the "reverse if" condition above. Interceptors are now a second layer over
registration, for `ValueMapper.Map<TSource,TDestination>` calls on generated pairs only:

- They come from a second build of the generator against Roslyn 4.12 (.NET SDK 9.0.100 and later),
  and only when the consuming build lists the `ValueMapperUtility.Generated` namespace for
  interceptors and uses C# 11 or later. Otherwise registration serves the call as before.
- An intercepted call forwards to the public method when an ignored set is passed, rejects a null
  source and wraps constructor exceptions as the runtime does.
- Calls inside expression trees and query expressions are left alone, because the tree records the
  method called.
- An intercepted call does not touch the runtime's caches: `Clear` and `ClearCaches` have nothing
  to rebuild for it, and a manual registration for the same pair does not replace it.

Nested objects (#221) follow the runtime's second tier: acyclic graphs only, at most 16 objects, and
no nested constructor that might run code, so no guard or depth counting is needed around them.

## ADR-2 Discovery

**Options**: analyse call sites; require an attribute or declaration.

**Decision**: analyse references to the `ValueMapper` methods that have two closed type arguments,
including method groups and `using static`. `MapToExisting` is not analysed: it always runs on the
runtime, so nothing would use a mapping generated for that call alone. Nested and element mappings
are inlined into the root mapping. Open generic callers, `object`-typed sources, reflection and assemblies built without the
generator use the runtime engine.

**Consequences**: zero configuration; some pairs are never generated, silently and correctly.

**Reverse if**: real applications mostly call through generic wrappers.

## ADR-3 Eligibility and fallback

**Options**: generate as much as possible and call into the runtime for the rest; generate only
whole pairs that are provably equivalent.

**Decision**: whole pairs only, with the eligibility rules of the second tier (`DirectMapping.cs`).
Selection happens before `StaticMapper<,>` builds anything, so an eligible pair compiles no
expression tree. The runtime keeps the existing gates (`CanRunInlined`, root operation) and checks
constructors of nested types with `InertConstructor`. Calls with an ignored set, `MapToExisting` and
any ineligible pair use the runtime. A registration with an unknown contract version is ignored.
An exception from generated code is never retried through the runtime.

Accessors: a setter or getter the generated code cannot legally access makes the pair ineligible;
`internal` ones in the same assembly are fine; `init` is allowed only when the assignment can never
be skipped. No `UnsafeAccessor` and no reflection workaround.

**Consequences**: no shared mapping context and no access to private state. Generated coverage is
narrower than the runtime's. The `MapList`, `MapToArray` and `MapToExistingList` paths must stop
building the first tier eagerly.

**Reverse if**: benchmark gaps concentrate in ineligible pairs.

## ADR-4 Packaging

**Options**: analyzer inside the `ValueMapper` package; separate package.

**Decision** (maintainer's choice): inside `ValueMapper`, under `analyzers/dotnet/cs`,
with the MSBuild property `ValueMapperGeneration=false` for runtime-only mode and a targets file that removes the analyzer on an
SDK that is too old. `ValueMapperCore` gains no runtime dependency.

**Why**: upgrading and rebuilding is then enough, and generator and runtime cannot drift apart in
version. A separate package needs an install step and a version-skew rule.

**Consequences**: every consumer runs the generator; the package grows; `release.yml` must pack it.

**Reverse if**: build-time cost or diagnostics bother consumers who do not want generation.

## ADR-5 Support matrix

| Consumer | Result |
|---|---|
| SDK 8.0.100 or later, C# 9 or later, targeting net6.0, net8.0 or net10.0 | generated where eligible |
| Older SDK, C# 8 or earlier, F#, VB | runtime, without a build warning |

**Decision**: the analyzer targets `netstandard2.0` and `Microsoft.CodeAnalysis.CSharp` 4.8.0.

**Evidence**: a 4.8 analyzer generates on SDK 8.0.300. A 4.12 analyzer on that SDK raises CS9057,
which fails a build that treats warnings as errors, hence the targets guard in ADR-4. Every row, on
SDK 6.0, 7.0, 8.0.100, 9.0.100 and 10.0, is checked by `tools/verify_package.py` (SG-702);
interception starts at 9.0.100.

**Reverse if**: SDK 6 or 7 consumers need generation.

## ADR-6 Semantics ownership

**Decision**: the runtime engine defines behaviour. The generator copies it, including known quirks,
and SG-205 runs one conformance suite against both. A behaviour change is made in both engines in
the same pull request.

**Reverse if**: a shared declarative rule model proves cheaper than two implementations.

## Engineering principles

The static API stays the facade and selection is one check (KISS). Eligibility reuses the second
tier's rules and checks instead of a second definition (DRY). Interceptors, a mapping context and
configuration are left out until evidence asks for them (YAGNI). Generator and runtime meet at one
registration type (SOLID, applied only there).

## Reflection on the generated path (SG-612)

From reading the code; nothing measures it. A warm `Map`, `TryMap`, `MapList`, `MapToArray` or
`MapToExistingList` call on a generated pair, with no ignored set, uses no reflection of the
library's own: it reads static fields and calls the generated delegate or loop.

Exceptions:

| When | Reflection |
|---|---|
| Once per process | `ValueMapper`'s static fields look up a few members |
| `Create`, once per pair | constructors and properties are read to plan and to build the report, even when construction is generated |
| Nested objects over the depth limit or under a collection element; a list subclass as source | the call goes to the runtime engine, which reflects while building that mapping |
| `ignoredProperties`, `MapToExisting`, `GetMappingReport`, pairs not generated | runtime engine |
| Enum values to text | `Enum.GetName` reads enum metadata inside the framework |

Intercepted calls on flat pairs go straight to the generated code and touch none of the above.

## Build cost (SG-614, SG-615)

Measured by `BuildCostTests` with the generator driver on one development machine (.NET 8, three
runs each; pairs have three members). Timings are indicative; the tests assert only the budget.

| Pairs | First run | After a one-member edit |
|---|---|---|
| 10 | 13 ms | 11-13 ms |
| 50 | 50-73 ms | 44-49 ms |
| 200 | 125-220 ms | 94-126 ms |

- Budget: a first run over 200 pairs stays under 10 seconds.
- An edit to one pair regenerates one output; the other pairs stay cached.
- The compiled assembly grows linearly, by 9,216 bytes at 10 pairs, 77,312 at 100 and 155,648 at
  200 (about 780 bytes per pair). Trimmed size was not measured.
- Nested pairs are inlined into the root mapping, so a child type used by several roots is emitted
  once per root. Compared by hand with one shared method per child type (eight members, net8.0):
  the assembly was 11,264 against 12,288 bytes with 10 roots and 60,416 against 71,680 with 100,
  about 110 bytes per extra use, and speed did not differ (8.7 ns inlined, 8.9 ns shared). Inlining
  is kept: it is simpler and the size only matters when many roots nest the same type.
- List elements are different: each element pair has one `Element_` method that every mapping
  copying such a list calls (SG-508). Inlining it was not measurably faster (100 elements: 563
  against 618 ns with four members, within noise; 1.204 against 1.210 us with 24).
