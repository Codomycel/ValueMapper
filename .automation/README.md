# ValueMapper Automation Controller

Python/SQLite pipeline that finds work, generates patches with Claude, and prepares them
for human review. Entry point: `python .automation/controller.py <command>` (`--help` lists
all commands).

## Schedule

Windows Task Scheduler, current user, daily (IST). Missed runs start when the machine is
next available; they wait for the controller lock instead of failing.

| Time | Task (`Automation-*`) | Command | AI |
|------|------|---------|----|
| 07:00 | ScanBugs | `scan-bugs` | none |
| 07:05 | Suggest | `suggest` | haiku, 1 session/day |
| 07:20 | PublishIssues | `publish-issues` | none |
| 07:30 | AdmitTasks | `admit-tasks` | none |
| 07:40 | RunQueue | `run-queue` | sonnet, 1 call per task |
| 08:00 | PushCandidates | `push-candidates` | none |
| 08:30 | ReviewQueue | `review-queue` | sonnet, high risk only |
| 09:00 | AutoPublish | `auto-publish-ready` | none; creates draft PRs |
| 09:15 | Report | `report` | none |
| disabled | MergeReady | `merge-ready` | none; `auto_merge_enabled=false` |

`schedule-install` only writes XML into `schedules/`; `install.ps1` registers it.

Desktop shortcuts (`create_shortcuts.ps1`): Run (`run_manual.ps1`), Stop Today
(`stop_today.ps1`), Status (`status_check.ps1`). The scripts use the absolute path of the
main checkout, so scheduled and manual runs execute whatever that checkout has checked out.

## GitHub identity

Writes happen only as `jeevasusej`, only to `Codomycel/ValueMapper`
(`core/github_identity.py`). The controller sets `GH_CONFIG_DIR=%LOCALAPPDATA%\ValueMapper-gh`,
drops `GH_TOKEN`/`GITHUB_TOKEN`/`GH_HOST`, and checks the login and the `origin` push URL
before writing. A mismatch fails the write. Log in once with that `GH_CONFIG_DIR` set:
`gh auth login`.

## Isolation

- Model calls (`PilotClaudeAdapter`): subscription login only, no API key fallback, no tools,
  MCP or slash commands, one turn, empty temporary working directory.
- Generated patches are not built or run locally on the schedule. `push-candidates` applies
  them on `origin/main` in a temporary worktree and pushes `automation/candidate/<task_id>`;
  `.github/workflows/validate-candidate.yml` builds and tests there with read-only permissions.
  This push needs only a passing scope check, not human approval.
- `dry_run`, `isolation_verified=false` and the path allow/protect lists in `config.json`
  gate the remaining code-execution paths. `validate-patch` requires `--human-approved`.
- `dotnet` runs with an allowlisted environment and MSBuild node reuse disabled.

## Quotas and model routing

`policies` in `config.json`: 1 suggestion session, 3 implementation calls (1 while
`pilot_mode` is on), 1 AI review per IST day, 1 retry per task. Quota history is in
`quota_log` and is never reset. `testing_allowance` applies only on its `date_ist` and only
to manual runs. Real subscription usage is not available to the controller
(`adaptive-status` reports `unavailable`).

Suggestions use `haiku`, implementation and review use `sonnet`. With
`impl_runner.allow_opus_escalation=true` (default false), a high-risk task whose sonnet patch
was rejected by review is retried on `opus`; the reason is logged.

## Review and approval gates

1. Suggestions: `auto_approve_suggestions=true` lets `publish-issues` file them without
   approval. Bugs are filed as issues too. `admit-tasks` approves eligible ones as tasks.
2. Every patch is stored in `proposed_patches` (`show-patch <patch_id>`); it is never applied
   to `main`.
3. High-risk patches need an AI review before a PR draft is publishable.
4. PRs are opened as drafts. Merging needs a non-author approval and passing CI, is pinned to
   the checked head commit, and is disabled (`auto_merge_enabled=false`).

## Task states and recovery

| Status | Meaning | Next step |
|--------|---------|-----------|
| `approved` | queued | picked up by `run-queue` |
| `patch_proposed` / `reviewed` | waiting on a human or review | `show-patch`, `review-pilot` |
| `blocked` | parked: stale, empty diff, unappliable patch, oversized prompt | human decides |
| `exhausted` | invalid responses reached the retry limit | human decides |

Parked tasks are never retried automatically.

- **Staleness** is checked before quota is reserved: a commit that closes the task's issue,
  a `known-issues.md` entry that is closed or whose cited code is gone, or an advisory package
  no longer referenced.
- **Claims and locks:** one global lock file (`runtime/controller.lock`); task status is
  re-read inside it. A lock whose process is dead is removed.
- **Crashes:** unfinished attempts become `interrupted` on the next start. Unhandled errors are
  recorded in `execution_log` with outcome `error`.
- **Failures:** rate limits stop the queue and count toward the circuit breaker
  (`reset-circuit-breaker` after investigating).
- **Duplicates:** issues are matched by fingerprint and PRs by task marker before creation.

## Stopping

| Action | Effect | Undo |
|--------|--------|------|
| `pause` | blocks automated work | `resume` |
| Stop Today shortcut | blocks model calls and GitHub writes until IST midnight, including runs already in progress | run shortcut, confirm |
| `emergency-stop` or `emergency-stop.bat` (run from repo root) | blocks all but read-only commands | `emergency-clear`, then `resume` |

## Troubleshooting

Start with `status`, `history --limit 20`, and `runtime/logs/controller-<date>.jsonl`.

| Symptom | Check |
|---------|-------|
| Scheduled task exit code 1, nothing in `history` | run the same command by hand; Claude or gh login expired |
| `refusing to write` / `refusing to push` | gh login in the `ValueMapper-gh` profile; `git remote -v` |
| `bug_scan_skipped_tests` | build the solution by hand; a long-lived MSBuild node started with a stripped environment causes `NuGet.targets ... 'path1'` errors until it exits |
| `stale_patch` | the patch no longer applies to `origin/main`; generate a new one |
| Docs after a merge | `docs-affected --base <sha>` lists candidates; it changes nothing and docs-only changes list nothing |

Compiler nullable warnings are not recorded as bugs (`include_nullable_warnings=false`).

## Runtime state

`.automation/runtime/` (not committed): `state.db`, `logs/`, `backups/`. Relative paths in
`config.json` resolve against the repository root. `runtime-migrate` moves state from the old
nested location (plan by default, `--apply` to copy after a backup).

## Tests

```
python -m pytest .automation/tests -q -p no:cacheprovider
```

No test calls Claude or GitHub. `preflight` runs environment checks before activation.
