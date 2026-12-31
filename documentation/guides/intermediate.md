# Intermediate

## Type conversions

Values are converted when the types differ. A conversion that fails usually leaves the property at its initial value; text that names no enum value throws.

[!code-csharp[](../../ValueMapper/Examples/Conversions.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/Conversions.txt)]

## Dictionaries

Dictionaries are copied, and keys or values may be converted.

[!code-csharp[](../../ValueMapper/Examples/Dictionaries.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/Dictionaries.txt)]

## Skipping properties for one call

Pass destination property names.

[!code-csharp[](../../ValueMapper/Examples/IgnoreAtRuntime.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/IgnoreAtRuntime.txt)]

## Updating an existing object

Useful for applying an update request to a loaded entity.

[!code-csharp[](../../ValueMapper/Examples/ExistingObject.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/ExistingObject.txt)]

## Finishing by hand

`afterMap` covers computed values.

[!code-csharp[](../../ValueMapper/Examples/AfterMap.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/AfterMap.txt)]
