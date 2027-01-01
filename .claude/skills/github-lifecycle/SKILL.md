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
   Merge with an explicit message, `gh pr merge <n> --squash --subject "<title> (#<n>)" --body "<text>"`,
   after checking it: `printf '%s' "<text>" | python tools/security_scan.py --text`.
   Write no AI attribution in commits, PRs, issues or comments (CLAUDE.md, Publishing safety).
5. Verify the merge commit on `origin/main` before closing or reporting the issue.

## Project board

Org project "ValueMapper — Development Roadmap" is the roadmap's source of truth.
`project-board.ps1` (this folder) manages it without AI calls; it needs the `project` scope.

```powershell
.\.claude\skills\github-lifecycle\project-board.ps1 -Action setup  # first run; safe to repeat
.\.claude\skills\github-lifecycle\project-board.ps1                # sync issues and PRs
```

- Run sync after opening, merging or closing an issue or PR. It adds open issues and moves items
  to PR Review or Done (merged, or issue closed as completed). The project's built-in close and
  merge workflows are off, so nothing else moves them.
- Set the other states by hand when they happen: In Progress when work starts, Research,
  Validation, Blocked (only when truly blocked). Keep a parent item in step with its subtasks.
- P12 drafts are pointers: defect details stay in `.claude/knowledge/known-issues.md`.
- Deferred work (P7-P12) stays a draft item. Convert it to an issue only when the user activates
  it, and do not label a deferred issue `bug`: the pipeline imports `bug` issues.
- `roadmap.json` only seeds missing items; after setup the board wins.

## Known failure patterns

- PRs are squash-merged, so a merged local branch still looks "ahead" of `main`. Confirm with
  `gh pr view <n> --repo Codomycel/ValueMapper --json state,mergeCommit`, not commit ancestry.
- Before pushing: `python tools/security_scan.py`. Stage files by name, never `git add -A` after a build.
  A finding is fixed by removing the data, never by weakening the rule.
