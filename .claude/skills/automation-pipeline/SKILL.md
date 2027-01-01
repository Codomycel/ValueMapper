---
name: automation-pipeline
description: Use when operating, debugging or changing the .automation Python pipeline (scan, admit, implement, review, publish, merge, quota, scheduling).
---

# Automation pipeline

CLI reference, configuration and security model: `.automation/README.md`. Current flag values
come from `.automation/config.json`, which can differ from the README's defaults.

## Entry points

- `controller.py` (CLI), `scheduler.py`, `run_manual.ps1`.
- `bug_detector.py` with `core/diagnostic_parser.py`: build, tests, `known-issues.md`, GitHub bugs.
- `core/task_admitter.py`, `core/impl_runner.py`, `core/patch_validator.py`,
  `code_reviewer.py`, `core/pr_merger.py`, `core/quota.py`.

```sh
python .automation/controller.py status      # run from the repository root
python .automation/controller.py preflight
python -m pytest .automation/tests -q
```

## Constraints

- GitHub writes go only through the isolated `ValueMapper-gh` profile
  (`core/github_identity.py`); a login or remote mismatch must fail, not be worked around.
- Stop Today blocks model calls and GitHub writes until IST midnight; do not clear it unasked.
- AI calls are quota-limited. Do not reset quota history, clear `EMERGENCY_STOP`, or delete
  runtime databases. Never commit runtime files.
- Commit, PR, issue and comment text must carry no AI attribution; the git and GitHub adapters refuse
  it through `core/attribution.py` (the rule itself lives in `tools/security_scan.py`).
- Keep `auto_merge_enabled=false` and `isolation_verified` flags unchanged unless the user
  asks. No paid API or other-provider fallback.

## Known failure patterns

- **Already fixed**: `core/staleness.py` parks provably stale tasks before quota is reserved,
  but fails open. Still verify against `origin/main`, and follow the format rule in
  `known-issues.md`.
- **No patch**: the model has returned an 11-character empty `diff` fence, or prose instead of
  a patch. The task is parked (`blocked`) or ends `exhausted` at the retry limit; neither retries
  automatically.
- **`git apply` fails**: the prompt held stale source context. Regenerate from current
  `origin/main` rather than forcing the patch.
- `core/impl_pilot.py` locates implementation excerpts by identifier, but
  `core/context_builder.py` (suggestions) still uses fixed `ValueMapper.cs` line numbers that
  drift as the file changes.

## History rewrite (2026-12-31)

- Branches and worktrees created before the rewrite must not be pushed; a local `pre-push` hook
  refuses them. Recreate the task branch from `origin/main` and re-apply the change.
- Never use `--no-verify` on a push, and never force an old candidate branch over a rewritten one.
- `schedule-list`/XML export writes the local interpreter path into `.automation/schedules/`;
  do not commit that. The scan rejects it.
