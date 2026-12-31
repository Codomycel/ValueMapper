# Best practices

- **Declare only what callers may see.** A DTO without `PasswordHash` cannot leak it.
- **Put `[ValueMapperMapping]` and `[ValueMapperIgnore]` on the destination type.**
- **Keep destination constructors and setters free of side effects.** Lists of 200 items or more may be
  mapped on several threads.
- **Map a list with one call** (`MapList`, `MapToArray`) instead of looping over `Map`.
- **Warm up at start-up** with `PreWarmMapping` if the first request's latency matters.
- **Check new DTOs with `GetMappingReport`** in a test, so that a renamed property does not silently stop being mapped.
- **Do not call `ClearCaches` in request code.** Every mapping is rebuilt afterwards.
- **Set `MaxMappingDepth` once at start-up.** It applies to the whole process.
