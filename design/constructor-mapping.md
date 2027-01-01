# Constructor destinations and polymorphism: decision records

Accepted 2027-01-01 under the authorization for remaining P15 design decisions (#166).
Neither is released; both can still change until a package ships them.

## ADR-7 Destinations created through constructors (#230)

**Problem**: `Map<TSource, TDestination>` requires `new()`, so positional records, get-only classes
and types with `required` members cannot be destinations.

**Options**

1. Remove `new()` from the existing methods. One API, but existing signatures change, and a
   destination that cannot be built becomes a run-time failure where it is a compile error today.
2. Add entry points without the constraint. Existing signatures, behaviour and compile-time checks
   stay; the API grows.
3. Require attributes or registration. Breaks zero configuration.

**Decision**: option 2. `Create<TSource, TDestination>(source)` and
`CreateList<TSource, TDestination>(items)`, with no constraint on `TDestination`. Further variants
are added only when asked for.

**Constructor selection** (one planning step, used by emission and by the runtime):

- A public parameterless constructor is used if there is one, and the pair then maps as with `Map`.
- Otherwise a public constructor is eligible when every parameter is matched by a source member or
  has a default value. Names match ignoring case, with the rename attributes of the property of the
  same name; conversions follow the property rules.
- The eligible constructor with the most matched parameters wins. A tie is an error naming both
  constructors; declaration order never decides.
- With no eligible constructor the call throws `InvalidOperationException` naming the unmatched
  parameters.
- `required` members must be matched, or set by a constructor marked `SetsRequiredMembers`.
- Settable and `init` properties not covered by a parameter are assigned during construction.
- A failing constructor surfaces as `TargetInvocationException`, as with `new()` destinations, and
  is not retried through the other engine. No partly built object is returned.
- Nested objects follow the same rules and count towards `MaxMappingDepth`. A cycle through
  constructor parameters cannot be built and gives the default value at the point it closes.

**Consequences**: the project convention "destinations always require `new()`" now applies to the
existing methods only. Record structs are built through their constructor. The generator emits a
constructor call only for shapes it can prove equivalent, and otherwise leaves the pair to the
runtime with a diagnostic.

Each engine has one planning step: the runtime reads reflection and the generator compiler symbols, so
they cannot share code. The generator covers a strict subset: one public constructor, every parameter
fed by a source property of the same type, no mapping attributes or required members. Parity tests
hold the two together.

**Reverse if**: a single `Map` proves necessary in practice and a relaxed constraint is shown to be
binary compatible for existing callers.

## ADR-8 Polymorphic mapping (#234)

**Use cases**: a list of a base type holding derived instances; a property declared as a base type
or interface.

**Options**: explicit derived-pair registration; attributes naming derived destinations; discovery by
the generator of derived types and name conventions.

**Decision**: not implemented. The declared type decides the mapping, as today. Registration and
attributes are configuration. Convention discovery would guess destination types, differ between
the engines for types the generator cannot see, and change which members existing calls copy.

**Reverse if**: users ask for it and accept an explicit opt-in.
