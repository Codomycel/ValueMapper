# Source generator and fallback

> Preview: available from 1.4.0-preview.1 (`dotnet add package ValueMapper --version 1.4.0-preview.1`). Version 1.3.0, the
> latest stable package, has only the runtime engine.

ValueMapper has two engines behind one API:

- the **runtime engine** compiles a delegate on first use, as in 1.3.0;
- the **source generator**, part of the same package, writes the mapping when your project builds.

You call the same methods either way. A pair is generated only when the generated code behaves like
the runtime engine; every other pair uses the runtime engine. Nothing needs to be configured.

## How a path is chosen

At build time the generator looks at calls with concrete type arguments to `Map`, `TryMap`,
`MapList`, `MapToArray`, `MapToExistingList`, `PreWarmMapping`, `Create` and `CreateList`. A pair is
generated when:

- the destination is a concrete class the generator can construct (for `Create` through a
  constructor, see [diagnostics](diagnostics.md));
- both properties are auto-properties that ordinary C# can read and write;
- each value is a plain copy, a supported conversion, a nested object that is itself eligible, or a
  copy of an array, list or dictionary.

At run time a generated pair still goes to the runtime engine for a call with `ignoredProperties`,
and for nested objects beyond `MaxMappingDepth` or inside a collection element. `MapToExisting` and
generic code that passes type parameters always use the runtime engine.

## The two generated paths

| Your build | What happens |
|---|---|
| .NET SDK 9.0.100 or later and C# 11 or later | `Map` calls on generated pairs are redirected to the generated code (interceptors); other methods use it through registration |
| .NET SDK 8.0.100 or later and C# 9 or later | generated code registers itself and the library calls it |
| Older SDK or C#, F#, Visual Basic | runtime engine, with no build warning |

An intercepted call does not use the runtime caches, so `Clear` and `ClearCaches` have nothing to do
for it.

## Check which path a pair takes

A pair that stays on the runtime engine is reported as the information diagnostic
[VMG001](diagnostics.md), with the reason. To see it in command-line builds, add to `.editorconfig`:

```ini
[*.cs]
dotnet_diagnostic.VMG001.severity = warning
```

To see the generated code, set `<EmitCompilerGeneratedFiles>true</EmitCompilerGeneratedFiles>` and
look under `obj/` for `Registrations_*.g.cs`.

## Turn generation off

```xml
<PropertyGroup>
  <ValueMapperGeneration>false</ValueMapperGeneration>
</PropertyGroup>
```

## Limits

Trimming and Native AOT are not supported. In a trimmed sample `Map` and `MapList` worked; under
Native AOT `MapList` threw. `Create` worked in both only where construction was generated.
