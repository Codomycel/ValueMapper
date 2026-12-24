# Code Review Task

You are reviewing a code change for the ValueMapper .NET library. Your task is to
analyse the diff below and produce a structured JSON review. You may only read the
diff — you must NOT edit files, run commands, or access the filesystem.

## Review Criteria

Evaluate the diff for each of the following:

1. **Functional correctness** — Does the change do what it claims? Are there logic
   errors, off-by-one errors, or missing null checks?
2. **Thread safety and cache invalidation** — Are shared caches (`StaticMapper<T>`,
   `Converter<T>`, `ConcurrentDictionary`) accessed and invalidated safely?
3. **Backward compatibility** — Does the change alter or remove any public API
   signatures, attributes, or observable behaviour?
4. **Null and type conversion handling** — Are nullable reference types handled
   correctly? Is `Convert.ChangeType` or `IConvertible` used safely?
5. **Performance regressions** — Does the change introduce unnecessary reflection,
   boxing, or inhibit the compiled-expression fast path?
6. **Security risks** — Does the change introduce injection, unsafe reflection, or
   credential exposure?
7. **Missing or weakened tests** — Are removed `Assert.*` calls or missing coverage
   for new branches present?
8. **Unnecessary dependencies** — Does the change add NuGet packages that could be
   replaced with BCL utilities?

## Output Format

Respond with ONLY a JSON object (you may use a markdown code fence):

```json
{
  "result": "passed | changes_required | inconclusive",
  "summary": "One to three sentence summary of the overall review.",
  "findings": [
    {
      "severity": "critical | major | minor | info",
      "file": "relative/path/to/file.cs",
      "line": 42,
      "description": "What is wrong.",
      "evidence": "The specific code line or pattern.",
      "recommendation": "How to fix it."
    }
  ]
}
```

Use `"passed"` when no actionable issues are found.
Use `"changes_required"` when one or more critical or major findings exist.
Use `"inconclusive"` only when the diff is too fragmented to reach a conclusion.

## Diff

```diff
{diff_text}
```
