# Advanced

## Handling errors



[!code-csharp[](../../ValueMapper/Examples/Errors.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/Errors.txt)]

## Circular references

Cycles are not detected on the way down; depth is capped instead. See [limitations](limitations.md).

[!code-csharp[](../../ValueMapper/Examples/CircularReferences.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/CircularReferences.txt)]

## Diagnostics, warm-up and caches



[!code-csharp[](../../ValueMapper/Examples/Diagnostics.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/Diagnostics.txt)]

## Concurrency

All mapping methods are safe to call from several threads.

[!code-csharp[](../../ValueMapper/Examples/Concurrency.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/Concurrency.txt)]

## Every method and overload

A second example of each public method, with the overloads that leave properties out.

[!code-csharp[](../../ValueMapper/Examples/Overloads.cs#full)]

Output:

[!code-text[](../../ValueMapper/Examples/Expected/Overloads.txt)]
