# Basic mapping

## Nested objects and lists

Nested classes and lists of classes are mapped recursively.

[!code-csharp[](../../ValueMapper/Examples/NestedObjects.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/NestedObjects.txt)]

## Collections

Use `MapList` for a list, `MapToArray` for an array and `MapToExistingList` to append.

[!code-csharp[](../../ValueMapper/Examples/Collections.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/Collections.txt)]

## Attributes

Put attributes on the destination class to rename or skip a property.

[!code-csharp[](../../ValueMapper/Examples/Attributes.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/Attributes.txt)]

## Same type

No copy is made between identical types.

[!code-csharp[](../../ValueMapper/Examples/SameType.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/SameType.txt)]
