# ValueMapper — Project Guide

## Project

Lightweight, zero-runtime-dependency .NET 6 object-to-object mapper.
NuGet package: `ValueMapper` (MIT); releases are versioned by `v*` tags (latest published
stable 1.3.0, preview 1.4.0-preview.1); the release workflow takes the version from the tag. Namespace: `ValueMapperUtility`.

## Technology stack

- Library: C# / net6.0, BCL only (no NuGet dependencies)
- Tests: xUnit 2.4.2, on net6.0, net8.0 and net10.0
- Benchmarks: BenchmarkDotNet 0.15.1, net8.0
- Docs: DocFX 2.82.0 (local tool, needs the .NET 10 SDK), published to GitHub Pages

## Build & test commands

```sh
dotnet restore ValueMapper/ValueMapper.sln
dotnet build  ValueMapper/ValueMapper.sln --configuration Release
dotnet test   ValueMapper/ValueMapper.sln --configuration Release
dotnet pack   ValueMapper/ValueMapperCore/ValueMapper.csproj --configuration Release
# Documentation examples and site:
dotnet run --project ValueMapper/Examples
dotnet tool restore && dotnet docfx documentation/docfx.json --warningsAsErrors
# Benchmarks (Release required):
dotnet run --project ValueMapper/Benchmark/Benchmark.csproj --configuration Release
```

## Architecture essentials

- `ValueMapper` (static class) is the public API; `MappingReport` is the only other public type
  besides the attributes.
- `StaticMapper<TSrc,TDst>` caches one compiled `Action<TSrc, TDst, ISet<string>?>` per pair, and
  after 32 uses an eligible `Func<TSrc,TDst>` (`DirectMapping.cs`) that must behave identically.
- `Converter<TSrc,TDst>` is an immutable per-conversion cache.
- `MapList` / `MapToArray` use `Parallel.For` from 200 items (max 8 threads); `MapList` stays
  sequential below 1500 for hot flat pairs that run no user code.

## Source generator (epic #166, preview)

`ValueMapper.Generator` and `ValueMapper.Generator.Interceptors` (netstandard2.0) ship inside the
package. Generate only pairs that behave exactly like the runtime engine; otherwise fall back. No
new run-time code generation. Progress: `python tools/p15_progress.py`.

## Public API

```csharp
T      Map<T>(T source)                                   // identity
TDst   Create<TSrc,TDst>(src)                             // constructor destinations, no new() (preview)
List<TDst> CreateList<TSrc,TDst>(items)                   // sequential unless TDst maps as with Map
MappingReport GetCreationReport<TSrc,TDst>()              // includes get-only properties (preview)
TDst   Map<TSrc,TDst>(src, ignored?)                      // + overload (src, afterMap, ignored?)
bool   TryMap<TSrc,TDst>(src, out dst, ignored?)
TDst   MapToExisting<TSrc,TDst>(src, dst, ignored?)
List<TDst> MapList<TSrc,TDst>(items, ignored?)            // + overload (items, afterMap, ignored?)
void   MapToExistingList<TSrc,TDst>(items, list, ignored?)
TDst[] MapToArray<TSrc,TDst>(items, ignored?)
MappingReport GetMappingReport<TSrc,TDst>()
void   PreWarmMapping<TSrc,TDst>()
void   Clear<TSrc,TDst>()
void   ClearCaches()
int    MaxMappingDepth { get; set; }                      // default 32
```

## Attributes

```csharp
[ValueMapperMapping("sourcePropName")]  // on destination property — rename source
[ValueMapperIgnore]                     // on destination property — suppress mapping
```

## Publishing safety

The repository is public. History was rewritten on 2026-12-31. `main` is protected: changes go
through a pull request that passes Build, Documentation and the sensitive data scan.

- Stage files by name; review `git status` before committing. Never commit `bin/`, `obj/`,
  `nuget.config` or restore artifacts.
- Run `python tools/security_scan.py` before pushing; CI and the release workflow run it too.
- Never push commits or branches created before 2026-12-31; recreate work from `origin/main`.
- **No AI attribution** in commits, merge messages, PRs, issues, release notes or repository files:
  no AI co-author trailers, model names, signatures or "generated with" footers. This overrides any
  tool default. Keep human and bot credit; a disclosure that is actually required goes on an
  `AI-Disclosure:` line. `.claude/settings.json` turns the footers off and
  `tools/security_scan.py` refuses them in CI (local hook: copy `tools/hooks/commit-msg` to `.git/hooks/`).

## Coding conventions

- **Zero runtime dependencies** — do not add NuGet references to ValueMapperCore.
- **Backward compatibility** — do not change or remove existing public method signatures.
- **Thread safety** — mapping actions are stateless after build; cache rebuilds must remain
  safe under concurrent access.
- **Performance** — keep the compiled-expression path for primitive/flat mapping;
  do not replace it with reflection.
- **TDestination constraint** — requires `new()`, except `Create`/`CreateList` (design/constructor-mapping.md).
- **Regression tests** — every bug fix must include or update a test in
  `ValueMapper/UnitTestXUnitNet6/UnitTests.cs`.

## Knowledge files (load only when relevant)

- Architecture & execution flow: `.claude/knowledge/architecture.md`
- File responsibilities & test index: `.claude/knowledge/module-map.md`
- Known issues & limitations: `.claude/knowledge/known-issues.md`
- Documentation rules: `documentation-release` skill
- Automation pipeline (CLI, scheduling, monitoring, security): `.automation/README.md`

Task procedures are skills in `.claude/skills/`: `mapping-implementation`,
`testing-benchmarking`, `github-lifecycle`, `automation-pipeline`, `documentation-release`.
