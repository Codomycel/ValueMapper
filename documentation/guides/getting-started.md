# Getting started

## Install

```shell
dotnet add package ValueMapper
```

The library targets .NET 6 and runs on later versions; the tests run on .NET 6, 8 and 10.

## First mapping

[!code-csharp[](../../ValueMapper/Examples/QuickStart.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/QuickStart.txt)]

## The three rules

1. Properties are matched **by name, ignoring case**. A destination property with no match is left alone.
2. The destination type needs a **public parameterless constructor** and settable properties.
3. If source and destination are the **same type**, you get the same instance back, not a copy.

## Next

[Basic mapping](basic.md), then [Intermediate](intermediate.md).
