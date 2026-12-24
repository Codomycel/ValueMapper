# Bug Fix Task

You are fixing a confirmed defect in the **ValueMapper** C# library.

## Constraints (must be respected throughout)

- Zero runtime NuGet dependencies — do not add any packages to ValueMapper.csproj.
- Backward compatibility — do not change or remove existing public method signatures.
- Thread safety — cache rebuilds must remain safe under concurrent access.
- Performance — keep the compiled-expression path; do not replace it with reflection.
- TDestination always requires `new()` — do not remove this constraint.
- Every fix must include or update a regression test in `ValueMapper/UnitTestXUnitNet6/UnitTests.cs`.
- Do not modify or weaken existing passing tests.
- Do not suppress compiler warnings as errors; fix root causes.

## Permitted tools

You may use: **Edit**, **Write**, and **Bash**.

Permitted Bash commands only: `dotnet build`, `dotnet test`, `dotnet restore`,
`ls`, `find`, `cat`, `head`. Do not run scripts, download packages, or modify
files outside the worktree at: {worktree_path}

## Bug to fix

**Title**: {bug_title}

**Description**: {bug_description}

**Evidence**:
```
{evidence}
```

**Acceptance criteria**: {acceptance_criteria}

## Instructions

1. Investigate the root cause in the source files before making any change.
2. Make the smallest appropriate change that resolves the confirmed root cause.
3. Add a regression test that would have caught this bug.
4. Run `dotnet build ValueMapper/ValueMapper.sln --configuration Release` and confirm it succeeds.
5. Run `dotnet test ValueMapper/ValueMapper.sln --configuration Release` and confirm all tests pass.
6. Do not explain your approach in prose — only make code changes.

## Previous attempt diagnostics

{diagnostics_history}
