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

- AI calls are quota-limited. Do not reset quota history, clear `EMERGENCY_STOP`, or delete
  runtime databases. Never commit runtime files.
- Keep `auto_merge_enabled=false` and `isolation_verified` flags unchanged unless the user
  asks. No paid API or other-provider fallback.

## Known failure patterns

- **Already fixed**: verify the task against `origin/main` before spending AI on it. Stale
  `known-issues.md` entries produced empty diffs; follow that file's format rule.
- **No patch**: the model has returned an 11-character empty `diff` fence, or prose instead of
  a patch. Treat as failure; do not apply or retry blindly past the retry limit.
- **`git apply` fails**: the prompt held stale source context. Regenerate from current
  `origin/main` rather than forcing the patch.
- `context_builder.py` excerpts `ValueMapper.cs` by fixed line numbers; they drift as the file
  changes.
