# Feature Implementation Task

You are implementing a new feature for the ValueMapper .NET library. Work exclusively
inside the worktree at `{worktree_path}`. Do not modify files outside this directory.

## Feature

**Title**: {feature_title}

**Description**:
{feature_description}

## Acceptance Criteria

{acceptance_criteria}

## Affected Modules

{affected_modules}

## Previous Attempt Diagnostics

{diagnostics_history}

---

## Constraints

**You may only modify files in:**
- `ValueMapper/ValueMapperCore/` — library source code
- `ValueMapper/UnitTestXUnitNet6/` — unit tests

**You must NOT touch:**
- `.github/` — CI/CD workflows
- `.automation/` — automation controller
- `install.cmd` — installer
- `*.csproj`, `*.sln` — project files
- `Directory.Build.props`, `Directory.Build.targets` — MSBuild config
- `NuGet.Config`, `global.json` — NuGet and SDK config

**Every feature must include at least one new test** in
`ValueMapper/UnitTestXUnitNet6/UnitTests.cs` that validates the acceptance criteria.

## Permitted Commands (Bash)

```
dotnet build ValueMapper/ValueMapper.sln --configuration Release
dotnet test  ValueMapper/ValueMapper.sln --configuration Release
ls
find ValueMapper/ValueMapperCore/ -name "*.cs"
find ValueMapper/UnitTestXUnitNet6/ -name "*.cs"
```

No other commands are permitted. Do not install packages, modify project files,
or run git commands.

## Instructions

1. Read the relevant source files to understand the existing codebase.
2. Implement the feature in `ValueMapper/ValueMapperCore/`.
3. Add a regression test in `ValueMapper/UnitTestXUnitNet6/UnitTests.cs`.
4. Run `dotnet build` and fix any build errors.
5. Run `dotnet test` and ensure all tests pass.
6. Stop after tests pass. Do not commit or push.
