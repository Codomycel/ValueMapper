# Generator diagnostics

The source generator is in development and is not part of a published package yet. It creates
mappings at build time for pairs it can reproduce exactly; every other pair is mapped at run time,
as before. Nothing needs to change in your code.

## VMG001: pair is mapped at run time

Informational: it never fails a build, also with warnings treated as errors. It is reported once
per pair and gives the reason, for example:

| Reason | Meaning |
|---|---|
| a setter or getter is not accessible | the runtime can use non-public accessors; ordinary C# cannot |
| not an auto-property on both sides | the property runs code of yours |
| needs a conversion or nested mapping that is not generated | not supported by the generator yet |
| two source properties have the same name ignoring case | the runtime rejects the pair |
| a type cannot be named from generated code | private, file-local or anonymous type |

A reason about a property names it; inside a nested object or list it also names the outer
property, for example `in 'Child', ...`.

For `Create` with a destination that has no public parameterless constructor, code is generated only
when there is one public constructor, each parameter has a source property of the same type, and no
mapping attributes or `required` members are involved.

No action is needed: the mapping works either way.
