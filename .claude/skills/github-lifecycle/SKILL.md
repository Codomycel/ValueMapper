---
name: github-lifecycle
description: Use for any ValueMapper GitHub work - issues, branches, pull requests, CI status, merging, issue closure, branch cleanup.
---

# GitHub issue and PR lifecycle

## Identity (check before any write)

Repository `Codomycel/ValueMapper` only, account `jeevasusej`. The `fork` remote is never a
target. Never use another gh profile.

```powershell
$env:GH_CONFIG_DIR = "$env:LOCALAPPDATA\ValueMapper-gh"
gh auth status
gh issue list --repo Codomycel/ValueMapper --state open
```

## Flow

1. `git fetch origin`; check the issue is still open, not fixed in `origin/main`, and has no
   open PR (`gh pr list --repo Codomycel/ValueMapper --search "<issue number>"`).
2. Branch from `origin/main`; never push to `main`. Preserve unrelated local work.
3. Test (`testing-benchmarking`), push to `origin`, open the PR with `--repo` and `Closes #N`.
4. Merge only when CI (`build.yml`) is green and required review or approval exists. Do not use
   admin bypass. `auto_merge_enabled` stays `false`.
5. Verify the merge commit on `origin/main` before closing or reporting the issue.

## Known failure patterns

- PRs are squash-merged, so a merged local branch still looks "ahead" of `main`. Confirm with
  `gh pr view <n> --repo Codomycel/ValueMapper --json state,mergeCommit`, not commit ancestry.
