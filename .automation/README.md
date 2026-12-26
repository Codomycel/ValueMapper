# ValueMapper Automation Controller

Autonomous pipeline that detects bugs, generates feature suggestions, and
implements fixes for the ValueMapper .NET 6 library. All execution is gated
behind configurable quota limits, a global controller lock, and an optional
emergency stop sentinel.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Architecture](#2-architecture)
3. [Prerequisites](#3-prerequisites)
4. [Installation](#4-installation)
5. [Configuration Reference](#5-configuration-reference)
6. [CLI Command Reference](#6-cli-command-reference)
7. [Feature Approval Workflow](#7-feature-approval-workflow)
8. [Bug Fix Approval Workflow](#8-bug-fix-approval-workflow)
9. [Draft PR Publication](#9-draft-pr-publication)
10. [Scheduling](#10-scheduling)
11. [Monitoring](#11-monitoring)
12. [Usage Limits and Pilot Mode](#12-usage-limits-and-pilot-mode)
13. [Troubleshooting](#13-troubleshooting)
14. [Emergency Stop](#14-emergency-stop)
15. [Security Model](#15-security-model)
16. [Live Activation Checklist](#16-live-activation-checklist)

---

## 1. Overview

The automation controller is a Python 3 / SQLite pipeline that:

- Runs a **daily bug detection scan** (deterministic, no AI) to flag regressions.
- Runs a **daily feature suggestion session** (Claude AI) to generate ideas.
- Implements **approved features and bug fixes** in isolated git worktrees.
- Gates all AI output behind a **human approval step** before code runs.
- Runs a **code review** (Claude AI) on every diff before PR publication.
- Publishes approved, reviewed implementations as **GitHub draft PRs**.

All writes are currently suppressed (`dry_run=true`). No AI calls run until
`isolation_verified` is explicitly set to `true`. No scheduled tasks are
registered until `install.ps1` is run with `dry_run=false` in `config.json`.

**Pipeline phases completed:**

| Phase | Description |
|-------|-------------|
| 4 | Quota enforcement, circuit breaker, controller lock |
| 5 | Feature suggestion (Claude AI) |
| 6 | Bug detection and scope validation |
| 7 | Approved feature implementation in isolated worktrees |
| 8 | Risk-based AI code review gate |
| 9.1–9.3 | Unified CLI, execution log, diff fingerprinting, PR publication |
| 9.4 | Windows Task Scheduler XML generation, scheduling commands |
| 9.5 | Monitoring: `report` command, emergency stop mechanism |
| 9.6 | Documentation (this file) |
| 9.7 | Preflight checks, live activation preparation |
| 9.8.x | Scheduling integration, issue publishing, task admission, CI polling, PR merger |
| 9.9 | End-to-end pipeline integration, 695 tests |
| 9.10 | Adaptive quota, weekly backlog clearance, stop-today, deferred tasks, auto-approve suggestions, 746 tests |

---

## 2. Architecture

```
controller.py          — Unified CLI entry point (all commands)
├── core/
│   ├── db.py          — SQLite connection + schema init
│   ├── quota.py       — Daily/weekly quota enforcement (IST clock)
│   ├── state.py       — Paused/running controller state
│   ├── circuit_breaker.py  — Opens after N consecutive failures
│   ├── scope_guard.py — Restricts AI changes to ValueMapper source only
│   ├── impl_runner.py — Runs implementation in isolated git worktree
│   ├── claude_adapter.py   — Claude CLI wrapper (gated by isolation_verified)
│   ├── github_adapter.py   — GitHub CLI wrapper (gated by dry_run)
│   ├── suggestion_store.py — Feature suggestion CRUD
│   ├── bug_store.py        — Bug detection result CRUD
│   ├── review_store.py     — Code review gate CRUD
│   ├── diff_classifier.py  — Risk classification for diffs
│   ├── git_pr_adapter.py   — Git worktree and diff utilities
│   └── subscription_quota.py — Adaptive quota policy, stop-today flag, deferred tasks
├── feature_suggester.py    — Daily suggestion orchestrator
├── feature_publisher.py    — Publishes suggestion as GitHub issue
├── code_reviewer.py        — Runs AI code review on PR diff
├── pr_publisher.py         — Publishes reviewed draft as GitHub PR
├── scheduler.py            — Windows Task Scheduler XML generator
├── preflight.py            — Pre-activation check module
└── tests/                  — pytest suite (451 tests)
```

**Key SQLite tables:**

| Table | Purpose |
|-------|---------|
| `tasks` | Implementation tasks (feature / bug_fix) with status lifecycle |
| `pr_drafts` | Generated PR content waiting for review and publication |
| `pr_publications` | Idempotent publication tracking (prevents double-publish) |
| `quota_log` | Per-day/week usage counts |
| `execution_log` | Full command audit trail with trigger source |
| `circuit_breaker` | Failure counter and state (closed/open) |
| `controller_meta` | Key-value store for controller state (paused, etc.) |
| `review_gate` | Code review results per draft (fingerprinted) |
| `deferred_tasks` | Tasks deferred by adaptive quota (with reason and resume_after timestamp) |
| `backlog_clearance_mode` | Singleton row; persists weekly backlog clearance mode across restarts |

**Data flow:**

```
scan-bugs / suggest
     │
     ▼
 bugs / suggestions table
     │   (human approval required)
     ▼
run-queue → impl_runner → pr_drafts
     │
     ▼ (human approval required)
review-queue → code_reviewer → review_gate
     │
     ▼ (auto or manual)
publish-pr → pr_publications → GitHub Draft PR
```

---

## 3. Prerequisites

| Tool | Required version | Purpose |
|------|-----------------|---------|
| Python | ≥ 3.11 | Controller runtime |
| Git | any recent | Worktree isolation, diff generation |
| .NET SDK 6.0 | ≥ 6.0.x | Build and test (library + tests projects) |
| .NET SDK 8.0 | ≥ 8.0.x | Build (Benchmark project) |
| GitHub CLI (`gh`) | any recent | Issue and PR creation |
| Claude CLI (`claude`) | any recent | AI suggestion, implementation, review |

No Python packages are required. The controller uses only the standard library.

---

## 4. Installation

```powershell
# 1. Clone repository (already done)
# 2. Verify prerequisites
python .automation/controller.py preflight

# 3. Review config (keep dry_run=true until ready)
notepad .automation/config.json

# 4. Run any command to initialize the SQLite database
python .automation/controller.py status
```

**Scheduled tasks** (not yet activated):

```powershell
# Write XML files only — does NOT register with Windows Task Scheduler
python .automation/controller.py schedule-install

# Inspect generated XMLs
python .automation/controller.py schedule-list
```

To register tasks, see [Section 16 — Live Activation Checklist](#16-live-activation-checklist).

---

## 5. Configuration Reference

File: `.automation/config.json`

| Key | Type | Default | Description |
|-----|------|---------|-------------|
| `dry_run` | bool | `true` | When true, suppresses all GitHub writes and git commits |
| `pilot_mode` | bool | `false` | When true, caps `max_daily_impl_tasks` to 1; lifted after regression verification |
| `auto_publish_enabled` | bool | `false` | Enables `auto-publish-ready` command; must be explicitly activated |
| `db_path` | string | — | SQLite database file path; relative values resolve against the repository root |
| `lock_path` | string | — | Controller lock file path; relative values resolve against the repository root |
| `log_dir` | string | — | Log directory; relative values resolve against the repository root |
| `policies.max_daily_impl_tasks` | int | 3 | Maximum implementation runs per day (IST) |
| `policies.max_daily_feature_suggestions` | int | 1 | Daily suggestion sessions |
| `policies.max_daily_ai_reviews` | int | 1 | Daily code review sessions |
| `policies.max_consecutive_failures` | int | 3 | Circuit breaker threshold |
| `policies.max_retry_attempts` | int | 2 | Retries before marking task exhausted |
| `impl_runner.isolation_verified` | bool | `false` | Must be `true` to allow live Claude calls for implementation |
| `impl_runner.worktree_base` | string | — | Directory for isolated git worktrees |
| `impl_runner.build_timeout_seconds` | int | 120 | Build/test timeout |
| `code_reviewer.isolation_verified` | bool | `false` | Must be `true` to allow live Claude calls for review |
| `scheduling.schedules_dir` | string | — | Directory where XML task files are written |
| `scheduling.max_recent_run_minutes` | int | 20 | Grace window for missed-run deduplication |
| `github_publisher.auto_approve_suggestions` | bool | `false` | When true, `pending_approval` suggestions are auto-approved before publishing |
| `adaptive_quota.five_hour_pause_threshold_pct` | int | 70 | Pause AI calls when five-hour usage ≥ this % (applied only when fresh data available) |
| `adaptive_quota.weekly_backlog_clearance_pct` | int | 50 | Weekly backlog mode activates when weekly usage < this % and reset is within 24 h |
| `adaptive_quota.weekly_backlog_clearance_hours` | int | 24 | Hours before weekly reset that trigger backlog clearance mode |
| `adaptive_quota.final_four_hour_mode_hours` | int | 4 | Hours before weekly reset that activate final-hour mode (bypasses weekly % check) |

---

## 6. CLI Command Reference

All commands: `python .automation/controller.py <command> [options]`

### Information commands (always available)

| Command | Description |
|---------|-------------|
| `status [--json]` | Controller state, circuit breaker, quotas, task summary |
| `report [--daily] [--weekly] [--json]` | Execution summary with quota, task, and PR stats |
| `history [--limit N] [--json]` | Last N executions from execution_log |
| `suggestions [--status STATUS] [--json]` | List feature suggestions |
| `bugs [--status STATUS] [--json]` | List detected bugs |
| `drafts [--json]` | List PR drafts with review and publication status |
| `schedule-list [--json]` | List the 6 scheduled task specs |
| `preflight [--json] [--check NAME[,NAME,...]]` | Pre-activation environment checks |

### Trigger commands

| Command | Description |
|---------|-------------|
| `suggest [--trigger manual\|scheduled]` | Run daily feature suggestion session |
| `scan-bugs [--trigger manual\|scheduled]` | Run deterministic bug scan |

### Approval commands

| Command | Description |
|---------|-------------|
| `approve-suggestion <fingerprint>` | Move suggestion from `pending` → `approved` |
| `publish-suggestion <fingerprint>` | Publish approved suggestion as GitHub issue |
| `approve-feature <fingerprint>` | Move published suggestion to `implementation_approved` |
| `approve-bug <bug_id>` | Move bug from `pending` → `approved` for implementation |
| `approve <task_id>` | Approve a pending implementation task |

### Execution commands

| Command | Description |
|---------|-------------|
| `run <task_id> [--dry-run]` | Run a single approved task |
| `run-queue [--dry-run]` | Execute all approved tasks sequentially (up to quota) |
| `review <task_id>` | Run AI code review on a task's PR diff |
| `review-queue [--dry-run]` | Review all review-pending drafts up to quota |
| `publish-pr <draft_id> [--dry-run]` | Publish a reviewed draft as a GitHub draft PR |
| `auto-publish-ready [--dry-run]` | Publish all review-satisfied drafts (disabled by default) |

### Submission commands

| Command | Description |
|---------|-------------|
| `submit <feature\|bug_fix> <title> [--risk low\|high] [--approve]` | Submit and optionally approve a task |

### Schedule commands

| Command | Description |
|---------|-------------|
| `schedule-list [--json]` | Show the 10 task spec definitions |
| `schedule-install [--output-dir DIR]` | Write XML files only (never registers tasks while dry_run=true) |
| `schedule-remove` | Show removal instructions |

### Controller state commands

| Command | Description |
|---------|-------------|
| `pause` | Pause the controller (blocks run-queue, suggest, etc.) |
| `resume` | Resume from paused state |
| `reset-circuit-breaker` | Reset circuit breaker to closed state |
| `pilot-mode [on\|off\|status]` | Show or change pilot mode (1 impl/day vs 3/day) |
| `emergency-stop` | Write emergency sentinel; sets paused (see Section 14) |
| `emergency-clear` | Remove sentinel only — does NOT auto-resume (run `resume` separately) |
| `adaptive-status` | Show current adaptive quota mode, stop-today flag, and subscription usage |
| `deferred-tasks` | List tasks deferred by adaptive quota (with reason and resume time) |

---

## 7. Feature Approval Workflow

```
1. Daily suggestion (manual or scheduled):
   python controller.py suggest

2. Review suggestions:
   python controller.py suggestions

3. Approve a suggestion (pending → approved):
   python controller.py approve-suggestion <fingerprint>

4. Publish approved suggestion as GitHub issue (approved → published):
   python controller.py publish-suggestion <fingerprint>

5. Approve for implementation (published → implementation_approved):
   python controller.py approve-feature <fingerprint>

6. Run implementation (creates PR draft):
   python controller.py run-queue

7. Review the generated diff:
   python controller.py review-queue

8. Publish draft PR (after review gate satisfied):
   python controller.py publish-pr <draft_id>
```

### 7-runtime. Canonical runtime state

Runtime paths are resolved against the repository root (the directory containing `.automation/`),
not the current working directory. `python controller.py suggest` run from the repository root,
from `.automation/`, or from a scheduled task reads and writes the same database, lock and logs:

```
db_path   -> <repo>/.automation/runtime/state.db
lock_path -> <repo>/.automation/runtime/controller.lock
log_dir   -> <repo>/.automation/runtime/logs
```

Earlier runs started from `.automation/` and wrote to `.automation/.automation/runtime/`. To move
that state into the canonical location:

```
python controller.py runtime-migrate            # plan only (default); prints both locations and row counts
python controller.py runtime-migrate --apply    # back up, then copy
```

- If only the legacy database holds state, `--apply` backs it up to `<repo>/.automation/runtime/backups/`, copies it into the canonical path, and copies log files that do not already exist there.
- If both databases hold state, the command stops and changes nothing. Merge manually.
- The legacy files are never deleted. Canonical log files are never overwritten.

### Suggestion outcomes

Each suggestion session records an `outcome` in `suggestion_sessions`, together with
`response_chars`, `suggestions_parsed` and `suggestions_skipped`:

| Outcome | Meaning |
|---|---|
| `persisted` | At least one new suggestion was stored as `pending_approval` |
| `duplicate` | The model proposed suggestions, but all matched existing titles or fingerprints |
| `no_suggestion` | The model returned an empty array; no credible suggestion was found |
| `validation_failed` | The response was not a valid suggestion array |
| `invocation_failed` | The CLI returned a non-zero exit or the call failed |
| `rate_limited` | The CLI reported a rate limit |

Raw model responses and token or cost metadata are not stored. Only the response length is kept.

Every attempted live inference consumes the single daily analysis session, including outcomes that
store nothing. Dry-run and blocked attempts before inference do not consume it. Quota is never reset
or retried automatically.

### Suggestion context

The context is assembled in this order, under an 8,000-character budget: `CLAUDE.md`, the module map,
changed ValueMapper files (automation files are excluded), recent commits, and known issues. Sections
are added until the budget is reached, so later sections may be dropped. The known-issues file is
the first to be cut when the budget is tight.

---

### 7a. Live suggestion pilot (single manual call)

`suggest --pilot-suggest-once` performs exactly one live Haiku call to generate one feature
suggestion, stored as `pending_approval`. Global `dry_run` stays `true` in `config.json`; the
override applies only to this invocation.

```
python controller.py suggest --pilot-suggest-once
```

Restrictions enforced before and during the call:

- Claude executable: PATH first, then `%USERPROFILE%\.local\bin\claude.exe`. The absolute path is used for auth and inference.
- The CLI's `--help` must document every restriction flag; otherwise the pilot refuses before any quota is consumed.
- `claude auth status --json` must show a `claude.ai` login on a `pro`/`max`/`team` subscription, not expired. API-key auth is refused. `ANTHROPIC_API_KEY`, `GH_TOKEN` and `GITHUB_TOKEN` are removed from the child environment.
- Model `haiku`; one invocation, no retries; `--tools ""`, `--disallowedTools "mcp__*"`, `--safe-mode` (disables CLAUDE.md auto-loading, hooks, skills and MCP servers), `--restricted` (ignores user/project/local settings), `--strict-mcp-config` with an empty MCP config, `--disable-slash-commands`, `--no-session-persistence`, `--permission-prompts none`, `--max-budget-usd 0.50`.
- `--bare` is deliberately not used: its help text states that Anthropic auth is limited to `ANTHROPIC_API_KEY` or `apiKeyHelper`, so a Team/OAuth login would not work with it.
- Hook and context-loading suppression is verified by flag presence in `--help` and by argv tests. Runtime suppression has not been observed, because that requires a live call.
- One invocation does not guarantee exactly one internal model request. The CLI may retry or fall back internally; the pilot only guarantees one call from the controller, and rejects any response that reports more than one turn.
- Prompt sent on stdin; working directory is an empty temporary directory outside the repository.
- Repository context capped at 8,000 characters. Response must be a single turn; a multi-turn or non-JSON response is rejected.
- Quota (daily suggestion session), duplicate detection (DB and GitHub `ai-suggested` issues, read-only), emergency stop and circuit breaker checks all apply as in `suggest`.
- `--max-turns` is not passed: this CLI build does not document it. The single-turn limit is enforced by disabled tools plus the `num_turns` check on the response.

The command prints a JSON report: status, model, `ai_calls`, auth summary (no account identifiers),
token usage and duration from the CLI envelope, the stored suggestion, and remaining daily quota.
Nothing is published; use `approve-suggestion` and `publish-suggestion` afterwards.

---

## 8. Bug Fix Approval Workflow

```
1. Daily bug scan (manual or scheduled):
   python controller.py scan-bugs

2. Review bugs:
   python controller.py bugs

3. Approve a bug for implementation (pending → approved):
   python controller.py approve-bug <bug_id>

4. Run implementation:
   python controller.py run-queue

5. Review the generated diff:
   python controller.py review-queue

6. Publish draft PR:
   python controller.py publish-pr <draft_id>
```

---

## 8a. Supervised Implementation Pilot (Phase 9.8)

The supervised pilot provides a manually-triggered, single-use path for AI-assisted
patch generation and code review. All safety flags remain unchanged (`dry_run=true`,
`isolation_verified=false`, `pilot_mode=true`, `auto_publish_enabled=false`).

### Workflow

```
approved task
    │
    ▼  impl-pilot (one Sonnet call, no tools)
patch_proposed  ──  proposed_patches row  ──  show-patch to inspect
    │
    ▼  review-pilot (one Sonnet call, no tools)
reviewed        ──  reviews row  ──  gate: review_changes_required or review_passed
                                     warning gate overrides AI result
```

### Step 1 — Generate a proposed patch

```powershell
# Requires the task to be in 'approved' status
python controller.py impl-pilot <task_id>
```

Consumes one `daily_impl` quota slot. Saves diff to `proposed_patches` table;
sets task status to `patch_proposed`. Never applies the patch.

### Step 2 — Inspect the patch

```powershell
python controller.py show-patch <patch_id>
# To view only metadata without the diff:
python controller.py show-patch <patch_id> --no-diff
```

Read-only. Shows `scope_ok`, `risk_level`, `scope_violations`, cost metadata,
and any linked review result.

### Step 3 — Run supervised code review

```powershell
# Pass each new compiler warning with --warning (repeatable)
python controller.py review-pilot <task_id> \
  --patch-id <patch_id> \
  --test-count 25 \
  --warning "CS8604 line 137: Possible null reference argument for parameter 'method'" \
  --warning "CS8604 line 169: Possible null reference argument for parameter 'method'" \
  --warning "CS8604 line 183: Possible null reference argument for parameter 'method'"
```

Consumes one `daily_review` quota slot. Stores review record; sets task status to
`reviewed`. Updates the PR review gate if a draft exists.

### Warning gate

**New compiler warnings block PR readiness independently of the AI review result.**
If any `--warning` values are passed, `pr_ready=False` and `gate=review_changes_required`
regardless of whether the AI says `passed`.

### Verified live execution (2026-12-25)

| Field | Value |
|-------|-------|
| Task | `02d9c79cdb2c5847` — Fix CS8625/CS8600 nullable annotations |
| Patch | `b4cd47ae-c913-4eb0-a665-ff316f72c2a9` |
| Patch scope_ok | true |
| Build | succeeded |
| Tests | 25/25 passing |
| New warnings | 3 × CS8604 at lines 137, 169, 183 |
| `ai_result` | `changes_required` |
| `warnings_blocked` | `True` |
| `pr_ready` | `False` |
| `gate` | `review_changes_required` |

**Next step**: resolve the 3 CS8604 warnings before this patch can be published.
The warnings are downstream effects of promoting `PropertyInfo src = null` to
`PropertyInfo? src = null` — the nullable local is passed to `Expression.Call` which
expects a non-nullable `MethodInfo`. A null guard or cast at lines 137, 169, 183 is required.

### Limitations

- `isolation_verified=false` — the worktree isolation architecture is documented but
  not yet enabled. The pilot command bypasses this gate intentionally.
- `dry_run=true` — no git commits, pushes, or GitHub writes are performed.
- One invocation per command; zero retries. If the AI call fails, the quota slot is
  consumed and the operator must investigate before re-running.
- SQLite I/O errors after quota reservation are reported as `failed` without
  automatically retrying; the operator must check `show-patch` and re-run if the
  review record was not persisted.
- A `review_changes_required` gate blocks `publish-pr` at both pre-lock and
  inside-lock checks in `pr_publisher.py`.

---

## 9. Draft PR Publication

**Prerequisites before a draft can be published:**

1. Task status is `succeeded` with a valid diff.
2. Code review gate is `satisfied` (review ran and approved the diff by fingerprint).
3. No `pr_publications` row for this draft, or status is `failed` (not `published`/`publishing`).
4. `dry_run=false` in `config.json` for live publication.
5. `isolation_verified=true` is **not** required for publication — only for Claude calls.

**Publication lifecycle:**

```
(no row)  →  pending  →  publishing  →  published
                                   ↘  failed  (retryable)
                                   ↘  interrupted  (reconciled before retry)
```

Interrupted publications are reconciled before retrying. A `published` row is
never overwritten. The diff fingerprint is re-verified before publication even
if the review gate was previously satisfied, to detect branch divergence.

**Manual publication:**
```powershell
python controller.py publish-pr <draft_id>
```

**Automatic publication** (disabled by default):
```powershell
# Requires auto_publish_enabled=true in config.json
python controller.py auto-publish-ready
```

---

## 10. Complete Pipeline Flow

The full automated pipeline. The only manual step is GitHub PR approval.

```
Daily schedule (IST) — single morning window, no overnight batch:

07:00  scan-bugs          Deterministic scan → bug_reports in DB
07:05  suggest            Haiku generates feature suggestions → DB
07:20  publish-issues     Creates GitHub issues from bugs + suggestions (fingerprint dedup)
07:30  admit-tasks        Policy-based admission → approved tasks (ready for run-queue)
07:40  run-queue          Sonnet generates patch diff → proposed_patches (not applied)
08:00  push-candidates    Applies diff + pushes to automation/candidate/* branch for CI
08:30  review-queue       Sonnet reviews diff → review result stored (waits for CI)
09:00  auto-publish-ready Creates GitHub PR (disabled by default)
09:15  report             Daily execution summary

Disabled (auto-merge off):
  merge-ready     Defined but disabled in Task Scheduler; run manually when needed

Manual-only steps:
  validate-patch  Apply patch to worktree + run dotnet build/test (requires human approval)
  push-candidate  Push candidate branch for GitHub Actions CI (requires push_candidates_enabled)
  publish-pr      Publish PR draft to GitHub (requires dry_run=false)
  merge-ready     Run manually to check/merge a specific PR after human approval

Human step (GitHub UI):
  → Approve PR → run merge-ready manually → merges → closes issue
```

**Stage dependency enforcement:**
Each stage checks controller state and DB before proceeding — it exits cleanly
when upstream results are absent, rather than failing or duplicating work.
Time gaps between stages provide headroom for typical execution durations; the
controller's quota, lock, and circuit-breaker guards prevent duplicate runs and
cascade failures regardless of the trigger timing.

**Capability gates (all disabled by default):**

| Gate | Config key | Enables |
|------|-----------|---------|
| Haiku suggestions | `feature_suggester.scheduled_live_enabled` | Scheduled suggest |
| Sonnet impl | `impl_runner.scheduled_impl_enabled` | Scheduled run-queue (patch gen) |
| Sonnet review | `code_reviewer.scheduled_review_enabled` | Scheduled review-queue |
| Issue publishing | `github_publisher.publish_suggestions_enabled` / `publish_bugs_enabled` | publish-issues |
| Task admission | `task_admitter.auto_admit_enabled` | admit-tasks |
| Candidate push | `impl_runner.push_candidates_enabled` | push-candidate (CI trigger) |
| Auto merge | `impl_runner.auto_merge_enabled` | merge-ready (live merges) |
| Auto publish | `auto_publish_enabled` | auto-publish-ready |

**New manual commands (Prompt 2):**

```powershell
# Push scope-validated patch branch for GitHub Actions CI
python controller.py push-candidate <patch_id> [--dry-run]

# Poll CI status for a candidate branch PR
python controller.py poll-ci --task-id <task_id>
python controller.py poll-ci --pr-number <N> --wait --timeout 600

# Merge approved PRs (checks approval + CI before merging)
python controller.py merge-ready [--dry-run]
```

---

## 10. Manual Execution (Desktop Shortcuts)

Three Windows Desktop shortcuts provide one-click manual execution without requiring
VS Code, a Claude session, or Administrator privileges.

| Shortcut | Script | Purpose |
|----------|--------|---------|
| **Run ValueMapper Automation** | `.automation/run_manual.ps1` | Execute today's eligible pipeline |
| **Stop ValueMapper Today** | `.automation/stop_today.ps1` | Pause automation for the rest of today (IST day) |
| **ValueMapper Automation Status** | `.automation/status_check.ps1` | Display today's status dashboard |

**Create or recreate shortcuts:**
```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .automation\create_shortcuts.ps1
```

**Run shortcut behaviour:**

- Runs all nine pipeline stages in dependency order: `scan-bugs` → `suggest` →
  `publish-issues` → `admit-tasks` → `run-queue` → `push-candidates` →
  `review-queue` → `auto-publish-ready` → `report`.
- Passes `--trigger manual` to every stage so manual testing allowances apply.
- Skips completed stages automatically (each stage's own idempotency logic).
- Respects daily quotas, controller lock, emergency stop, and circuit breaker.
- Saves a timestamped log to `.automation/runtime/logs/manual_run_<timestamp>.log`.
- Displays the final `report` output and keeps the terminal open for inspection.

**Stop Today shortcut behaviour:**

- Writes `.automation/runtime/stop-today.flag` with today's IST date.
- The flag is checked by `run_manual.ps1` before any pipeline stage runs.
- The flag expires automatically at the next IST midnight (00:00+05:30).
- Emergency stop is not affected; `stop-today` only blocks the manual shortcut.
- Running the **Run** shortcut after setting Stop Today prompts for confirmation
  to clear the flag; answering `yes` removes it and continues the run.

**Status shortcut behaviour:**

Displays controller state, circuit breaker, daily quotas, execution history (last 20),
bugs, suggestions, PR drafts, the daily report, and scheduled task definitions.
Also shows adaptive quota mode, stop-today status, and deferred tasks.
No quota is consumed.

**Scheduled tasks are unaffected.** The 7 AM IST schedule continues to run
independently. The controller lock prevents concurrent manual and scheduled runs.

---

## 10. Scheduling

Nine active tasks run in a single morning window (IST 07:00–09:15). All share
the same quotas, locks, approval gates, and circuit breaker as manual commands.
`StartWhenAvailable=true` catches up on missed triggers; `MultipleInstancesPolicy=IgnoreNew`
prevents overlapping runs. `LogonType=S4U` allows execution while Windows is locked.

| Task | IST time | UTC time | Controller command | Enabled |
|------|----------|----------|--------------------|---------|
| `Automation-ScanBugs` | 07:00 | 01:30Z | `scan-bugs --trigger scheduled` | yes |
| `Automation-Suggest` | 07:05 | 01:35Z | `suggest --trigger scheduled` | yes |
| `Automation-PublishIssues` | 07:20 | 01:50Z | `publish-issues --trigger scheduled` | yes |
| `Automation-AdmitTasks` | 07:30 | 02:00Z | `admit-tasks --trigger scheduled` | yes |
| `Automation-RunQueue` | 07:40 | 02:10Z | `run-queue --trigger scheduled` | yes |
| `Automation-PushCandidates` | 08:00 | 02:30Z | `push-candidates --trigger scheduled` | yes |
| `Automation-ReviewQueue` | 08:30 | 03:00Z | `review-queue --trigger scheduled` | yes |
| `Automation-AutoPublish` | 09:00 | 03:30Z | `auto-publish-ready --trigger scheduled` | yes |
| `Automation-Report` | 09:15 | 03:45Z | `report --trigger scheduled` | yes |
| `Automation-MergeReady` | — | — | `merge-ready --trigger scheduled` | **no** |

`Automation-MergeReady` is registered but disabled (`<Enabled>false</Enabled>`
in XML and `auto_merge_enabled=false` in `config.json`). Run `merge-ready` manually.

**Write XML files** (safe — never registers tasks):
```powershell
python controller.py schedule-install
```

**Register tasks** (requires `dry_run=false` in config.json):
```powershell
# After editing config.json to set dry_run=false:
.automation\install.ps1
```

**Remove tasks:**
```powershell
.automation\uninstall.ps1
```

**Pause all scheduled tasks** (runs but exits immediately):
```powershell
python controller.py pause
# Resume:
python controller.py resume
```

**Emergency stop** (halts all in-flight runs immediately):
```powershell
python controller.py emergency-stop
# Clear stop:
python controller.py emergency-clear
```

### Scheduled live adapter gating

Text-generation operations (suggestions, patch generation, code review text) require
only the per-capability flag. `isolation_verified` gates code-execution operations
(validate-patch, auto-publish-ready) where generated code actually runs in a worktree.

| Scheduled command | Gate | Live adapter | Output |
|-------------------|------|--------------|--------|
| `suggest` | `feature_suggester.scheduled_live_enabled` | Restricted Haiku | Text stored in DB |
| `run-queue` | `impl_runner.scheduled_impl_enabled` | Restricted Sonnet | Diff stored, not applied |
| `review-queue` | `code_reviewer.scheduled_review_enabled` | Restricted Sonnet | Review text stored |
| `scan-bugs` | — (deterministic, no AI) | None | — |
| `auto-publish-ready` | `auto_publish_enabled=true` + `dry_run=false` | None (gh CLI) | PR created |
| `validate-patch` | `isolation_verified=true` (manual command) | None (dotnet) | Patch applied in worktree |

All capability flags default to `false` and must be set explicitly.
`isolation_verified` and `auto_publish_enabled` remain `false` by default.

**Enable scheduled suggestion** (text-only Haiku call, no code runs):
```powershell
# Edit config.json:
# "feature_suggester": { "scheduled_live_enabled": true }
```

**Enable scheduled implementation** (Sonnet generates patch text; patch is stored,
not applied — human must review and run validate-patch):
```powershell
# Edit config.json:
# "impl_runner": { "scheduled_impl_enabled": true }
```

**Enable scheduled code review** (Sonnet reviews diff text; requires build_summary
from a previous validate-patch run):
```powershell
# Edit config.json:
# "code_reviewer": { "scheduled_review_enabled": true }
```

### Remaining blockers before activating scheduled live calls

`isolation_verified` does **not** need to change to enable text-generation calls.
The following are the actual prerequisites:

| # | Capability | Blocker | Required action |
|---|------------|---------|-----------------|
| 1 | `suggest` | No approved suggestion task | Approve a suggestion from the DB |
| 2 | `suggest` | Quota: 0 daily sessions | Leave `max_daily_sessions ≥ 1` |
| 3 | `publish-issues` | `publish_suggestions_enabled=false` | Set `github_publisher.publish_suggestions_enabled=true` |
| 4 | `publish-issues` | `publish_bugs_enabled=false` | Set `github_publisher.publish_bugs_enabled=true` |
| 5 | `admit-tasks` | `auto_admit_enabled=false` | Set `task_admitter.auto_admit_enabled=true` |
| 6 | `admit-tasks` | No published issues yet | Run `publish-issues` first |
| 7 | `run-queue` | No approved impl task | Run `admit-tasks` or `approve` a task manually |
| 8 | `review-queue` | No PR draft with `build_summary` | Run `validate-patch` on a task first |
| 9 | `review-queue` | No `proposed_patches` row | Generate a patch via `impl-pilot` first |
| 10 | All | `dry_run=true` | Patches and reviews work in dry-run; actual DB+GitHub writes need `dry_run=false` |
| 11 | Auto-publish | `auto_publish_enabled=false` | Intentional — do not enable without explicit approval |
| 12 | Validate-patch | `isolation_verified=false` | Intentional — gates worktree code execution only |

**Testing allowance note:** `testing_allowance` in config.json applies only to
`trigger=manual` commands (guarded by `manual_only: true`). Scheduled commands
never receive temporary quota bumps.

---

## 10b. Automatic Issue Creation and Task Admission

### Pipeline

```
scan-bugs / suggest
    ↓
publish-issues       ← creates GitHub issues (gated by github_publisher flags)
    ↓
admit-tasks          ← creates approved tasks from eligible issues (gated by task_admitter)
    ↓
run-queue            ← generates patch via restricted Sonnet (gated by scheduled_impl_enabled)
    ↓
[human: validate-patch]   ← applies patch to worktree, runs build+tests
    ↓
review-queue         ← AI code review (gated by scheduled_review_enabled)
    ↓
[human: publish-pr]  ← final PR approval
```

Only `validate-patch` and `publish-pr` require human interaction.

### Issue creation (`publish-issues`)

- Publishes approved suggestions and pending-approval bugs as GitHub issues.
- Uses fingerprint markers (`<!-- automation-fingerprint:... -->`) in issue bodies for
  deduplication across runs. An existing issue with the same fingerprint is recorded as
  `duplicate` and skipped — no second issue is created.
- GitHub credentials remain in the calling process environment. They are never passed to
  Claude execution. `GhCliAdapter` calls `gh` CLI directly.
- Excludes raw prompts, internal task IDs, and credentials from issue bodies.
- Gated per type: `github_publisher.publish_suggestions_enabled` and
  `github_publisher.publish_bugs_enabled` (both default `false`).

**Manual run:**
```powershell
python controller.py publish-issues
```

**Enable:**
```json
"github_publisher": { "publish_suggestions_enabled": true, "publish_bugs_enabled": true }
```

### Task admission (`admit-tasks`)

- Reads published issues from `github_issue_records` and creates auto-approved tasks.
- Policy decisions are deterministic — no Claude calls.
- All admission and rejection decisions are logged in `task_admission_records` for audit.

**Admission policy:**

| Condition | Decision |
|-----------|----------|
| Bug: `classification` is `noise` or `false_positive` | Reject |
| Bug: `severity` is `critical` or `high` | Admit as `bug_fix`, `risk_level=high` |
| Bug: `severity` is `medium` | Admit as `bug_fix`, `risk_level=low` |
| Bug: `severity` is `low` or `info` | Reject |
| Bug: status not `pending_approval`/`approved` | Skip |
| Suggestion: references protected files (`.csproj`, `.sln`, etc.) | Reject |
| Suggestion: `risk_level=high` and `admit_high_risk_features=false` | Reject |
| Suggestion: eligible | Admit as `feature`, auto-approved |
| Task already exists (DuplicateTask) | Skip |

**Manual run:**
```powershell
python controller.py admit-tasks
```

**Enable:**
```json
"task_admitter": { "auto_admit_enabled": true }
```

---

## 11. Monitoring

**Controller status:**
```powershell
python controller.py status
python controller.py status --json
```

**Execution report:**
```powershell
python controller.py report
python controller.py report --json
```

**Audit history:**
```powershell
python controller.py history
python controller.py history --limit 50 --json
```

**Example report output:**
```
=== Automation Report — 2026-12-24 (IST) ===
Controller:        running
Circuit breaker:   closed (failures: 0)
Dry-run:           YES
Pilot mode:        YES (1 impl/day)
Auto-publish:      DISABLED

Quota today (2026-12-24 IST):
  Feature suggestions:   0/1
  Implementation tasks:  0/1
  AI reviews:            0/1

Tasks (all):  total=0  succeeded=0  failed=0  blocked=0  pending=0  running=0

PR drafts:   total=0  published=0  in-progress=0
GitHub issues: (skipped — requires live API)

Scheduled runs today: 0
```

---

## 12. Usage Limits and Quota Policy

**Daily limits (IST midnight reset):**

| Counter | Pilot mode | Normal mode |
|---------|-----------|-------------|
| Feature suggestions | 1/day | 1/day |
| Implementation tasks | **1/day** | 3/day |
| AI code reviews | 1/day | 1/day |

**Pilot mode** (default: off) caps implementations to 1 per day. Pilot mode was
active during initial deployment; it is now off after regression verification
confirmed normal daily quota (3 impl/day) is safe.

```powershell
# Check current mode
python controller.py pilot-mode

# Re-activate pilot mode (1/day limit)
python controller.py pilot-mode on

# Deactivate (allow 3/day)
python controller.py pilot-mode off
```

**Adaptive quota policy:**

The controller evaluates Claude subscription usage before each AI call and adjusts
how many tasks run. Claude subscription rate-limit data is not machine-readable in
unattended mode, so the policy uses a conservative fallback when fresh data is
unavailable: allow work to proceed normally.

| Mode | Condition | Effect |
|------|-----------|--------|
| Normal | Five-hour usage < 70 % (or unavailable) | Full daily quota applies |
| Paused | Five-hour usage ≥ 70 % | Pause AI calls; dequeue tasks to deferred list |
| Weekly backlog clearance | Weekly usage < 50 % AND reset within 24 h | Run additional deferred tasks from prior days |
| Final four-hour | Weekly reset within 4 h | Activate backlog regardless of weekly % |

Deferred tasks are persisted in SQLite (`deferred_tasks` table) and resume after
the next quota reset. Backlog clearance mode is also persisted so a process restart
does not deactivate it mid-clearance.

```powershell
# Show current adaptive mode and subscription state
python controller.py adaptive-status

# List deferred tasks
python controller.py deferred-tasks
```

**Stop Today (manual override):**

Write a stop-today flag to pause all manual runs for the rest of the IST day
without affecting the emergency stop or the scheduled 07:00–09:15 window:

```powershell
# Via desktop shortcut or directly:
powershell -NoProfile -ExecutionPolicy Bypass -File .automation\stop_today.ps1

# The flag expires automatically at IST midnight.
# The Run shortcut will prompt to clear it on the next manual run.
```

**Circuit breaker** opens after `max_consecutive_failures` (default: 3) consecutive
task failures. While open, `run-queue` and `run` are blocked.

```powershell
# Reset after investigating failures
python controller.py reset-circuit-breaker
```

---

## 13. Troubleshooting

**"Controller is paused"**
```powershell
python controller.py resume
```

**"Circuit breaker is open"**
```powershell
# Investigate failures first
python controller.py history --limit 20
python controller.py reset-circuit-breaker
```

**"Quota exceeded"**
Quotas reset at IST midnight. Check the current date and remaining quota:
```powershell
python controller.py status --json
```

**"Lock acquisition failed"**
Another controller process is running. Wait for it to finish, or if the process
crashed, manually delete the lock file at `lock_path` from `config.json`.
Do not delete the lock while a process is actively running.

**"Emergency stop is active"**
```powershell
python controller.py emergency-clear
python controller.py resume
```

**"Stop today is active"** (manual runs blocked for today)
```powershell
# Check status
python controller.py adaptive-status

# Option 1: Clear via Run shortcut (prompts for confirmation)
# Option 2: Delete the flag file directly
Remove-Item ".automation\runtime\stop-today.flag"
# Flag auto-expires at IST midnight.
```

**"Build failed / bug_scan_skipped: reason=build_failed"**
Ensure the .NET SDK is installed and the solution builds from the correct path:
```powershell
dotnet build ValueMapper/ValueMapper.sln --configuration Release
```
The bug scanner always builds from `ValueMapper/` relative to the repository root,
not the current working directory.

**Suggestion stuck in `pending_approval`**
With `auto_approve_suggestions=true` in `github_publisher` config, suggestions are
auto-approved when `publish-suggestion` runs. Without it, approve manually:
```powershell
python controller.py approve-suggestion <fingerprint>
python controller.py publish-suggestion <fingerprint>
```

**Deferred tasks not resuming**
Check whether adaptive quota mode is still active or stop-today is set:
```powershell
python controller.py adaptive-status
python controller.py deferred-tasks
```

**"Diff fingerprint mismatch"**
The branch diverged after the review was run. Re-run the review:
```powershell
python controller.py review <task_id>
```

**"isolation_verified is false"**
AI calls are suppressed. Set `isolation_verified=true` in `config.json` only after
completing the [Security Model](#15-security-model) checklist.

---

## 14. Emergency Stop

The emergency stop mechanism halts all AI calls, builds, commits, pushes, and
PR publication immediately.

**Activate via Python:**
```powershell
python controller.py emergency-stop
```

**Activate without Python** (if Python is unavailable):
```bat
emergency-stop.bat
```

The `.bat` file writes only the sentinel file. It does **not** touch `controller.lock`.

**What is blocked during emergency stop:**
All commands except: `status`, `report`, `history`, `emergency-clear`, `preflight`,
`suggestions`, `bugs`, `drafts`, `schedule-list`.

**Recovery (two explicit steps):**
```powershell
# Step 1: Remove the sentinel
python controller.py emergency-clear

# Step 2: Resume automation (emergency-clear does NOT auto-resume)
python controller.py resume
```

**What the sentinel is:**
A file at `.automation/runtime/EMERGENCY_STOP`. File-based so it survives DB
corruption. Remove it manually if Python is unavailable:
```powershell
Remove-Item ".automation\runtime\EMERGENCY_STOP"
```

---

## 15. Security Model

**Isolation principles:**

1. **Removing Claude env vars alone does not establish isolation.** A separate
   process boundary is required between AI calls and credentialed git operations.

2. **GitHub credentials must be inaccessible during Claude calls.** Run
   `publish-pr` from a shell that has no `ANTHROPIC_API_KEY` set.

3. **Git hooks run on `git add` and `git commit` inside worktrees**, which share
   `.git/hooks/` from the main repo. Audit all executable hooks before enabling
   `isolation_verified`:
   ```powershell
   python controller.py preflight --check git_hooks
   ```

4. **`--no-verify` bypasses pre-commit hooks but NOT** index-time scripts,
   gitattributes filters, or server-side hooks.

5. **Worktrees share the main repo's `.gitattributes` and git config.** A
   `hooks.path` override in `.git/config` applies to all worktrees.

**Recommended publication process:**

```bat
REM publish.bat — run without ANTHROPIC_API_KEY
set ANTHROPIC_API_KEY=
python .automation\controller.py publish-pr <draft_id>
```

Never run `publish-pr` from inside a Claude session or from a shell that also
has Claude active.

**`isolation_verified` flag:**

This flag gates code-execution operations (validate-patch, auto-publish). It
does NOT need to be `true` for text-generation AI calls (suggest, impl, review).
Run preflight before changing it:
```powershell
python controller.py preflight
```
Preflight reports checks but **cannot verify** isolation is established — only
document what to review. The final verification is a human responsibility.

### PR Author Identity and Self-Approval Prevention

GitHub does not permit a user to approve their own PR. If the automation creates
PRs authenticated as your personal GitHub account (via `gh auth login`), you
cannot approve them yourself.

**Options:**

1. **Separate bot account** (recommended): Create a GitHub App or dedicated account
   for the automation. Configure `gh` CLI with that account in the automation process.
   Set `impl_runner.pr_author_login` to the bot's login.

2. **Team reviewer**: If PRs are created with your personal account, a team member
   approves them. No config change needed beyond setting `pr_author_login` to your
   own login so self-approval is detected and blocked.

The `merge-ready` command verifies `reviewer.login != pr_author_login`. Always
set `impl_runner.pr_author_login` to the GitHub login that creates PRs (the
currently authenticated `gh` account).

**GitHub Actions CI validation:**

The file `.github/workflows/validate-candidate.yml` runs on `automation/candidate/**`
branches. It has `permissions: contents: read` only — no publish credentials or
NuGet push steps. Generated code executes in GitHub's isolated Ubuntu environment,
not on the credential-bearing Windows controller machine.

---

## 16. Live Activation Checklist

Complete these steps in order before setting `isolation_verified=true` or
`dry_run=false`.

- [ ] 1. Run preflight and resolve all FAIL items:
  ```powershell
  python controller.py preflight
  ```

- [ ] 2. Verify .NET 6 and .NET 8 SDKs are installed:
  ```powershell
  dotnet --list-sdks
  ```

- [ ] 3. Verify Claude CLI is installed and authenticated:
  ```powershell
  claude --version
  claude auth status
  ```

- [ ] 4. Verify GitHub CLI is installed and authenticated:
  ```powershell
  gh auth status
  ```

- [ ] 5. Audit all executable git hooks in the main repo:
  ```powershell
  python controller.py preflight --check git_hooks
  Get-ChildItem .git\hooks | Where-Object { -not $_.Name.EndsWith('.sample') }
  ```

- [ ] 6. Confirm no gitattributes filters run on ValueMapper source files.

- [ ] 7. Run the full test suite (must pass all 746+ tests):
  ```powershell
  python -m pytest .automation/tests/ -q
  ```

- [ ] 8. Run one manual suggestion in dry_run mode and review output:
  ```powershell
  python controller.py suggest
  python controller.py suggestions
  ```

- [ ] 9. Set `isolation_verified=true` in `config.json` for `impl_runner`
  only after completing steps 1–8.

- [ ] 10. Run one implementation task manually (pilot mode: 1/day limit applies):
  ```powershell
  python controller.py run-queue
  python controller.py drafts
  ```

- [ ] 11. Set `isolation_verified=true` for `code_reviewer` after verifying
  the implementation output.

- [ ] 12. Set `dry_run=false` in `config.json` only after all above steps
  are complete and a publication process without `ANTHROPIC_API_KEY` is ready.

- [ ] 13. Run `validate-patch` on the first approved patch and confirm build passes.
  Worktree is preserved and `build_summary` is populated on the PR draft.

- [ ] 14. Register scheduled tasks (write XMLs, then install):
  ```powershell
  python controller.py schedule-install
  .automation\install.ps1
  ```

- [ ] 15. Enable scheduled text-generation capabilities one at a time in `config.json`
  (see "Remaining blockers" table in Scheduling section). Start with `suggest`.
  Note: `isolation_verified` does not need to be `true` for text-generation calls.

- [ ] 16. Monitor the first scheduled run:
  ```powershell
  python controller.py report
  python controller.py history --limit 10
  ```

**Exact activation commands (after all checks pass):**

```powershell
# 1. Enable scheduled suggestion
# Edit config.json: "feature_suggester": { "scheduled_live_enabled": true }

# 2. Install Task Scheduler tasks
.automation\install.ps1

# 3. Verify tasks are registered
Get-ScheduledTask -TaskPath "\Automation\" | Select-Object TaskName, State

# 4. Force-run a task to test (safe — exits if paused or dry_run=true):
Start-ScheduledTask -TaskName "\Automation\Automation-Suggest"

# 5. Pause all scheduled runs without unregistering:
python controller.py pause

# 6. Resume:
python controller.py resume

# 7. Unregister all tasks:
.automation\uninstall.ps1
```
