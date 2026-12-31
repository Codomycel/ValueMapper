# Recipes and examples

| Task | Example |
|---|---|
| Entity to DTO | [Getting started](getting-started.md) |
| API request and response | below |
| Orders with lines | [Nested objects](basic.md#nested-objects-and-lists) |
| Employee import with text fields | [Type conversions](intermediate.md#type-conversions) |
| Apply an update request | [Existing object](intermediate.md#updating-an-existing-object) |
| Hide a field for some callers | [Skipping properties](intermediate.md#skipping-properties-for-one-call) |
| Computed display values | [afterMap](intermediate.md#finishing-by-hand) |

## ASP.NET Core minimal API

Call the mapper directly; there is nothing to register in the service container.

[!code-csharp[](../../ValueMapper/Examples/WebApi.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/WebApi.txt)]
