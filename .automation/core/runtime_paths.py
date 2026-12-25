"""Canonical runtime paths and the one-time migration from the cwd-relative layout.

Config runtime paths are resolved against the repository root so manual and scheduled
commands read and write the same state regardless of working directory.

Earlier runs resolved the same config values against the .automation directory, which
produced .automation/.automation/runtime. migrate_legacy_runtime() moves that state into
the canonical location after taking a backup; it never deletes the legacy files.
"""
import contextlib
import os
import shutil
import sqlite3
from datetime import datetime

AUTOMATION_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_ROOT = os.path.dirname(AUTOMATION_DIR)

_STATE_TABLES = ("tasks", "attempts", "quota_log", "suggestion_sessions", "suggestions",
                 "execution_log", "bugs")


class MigrationConflict(RuntimeError):
    pass


def resolve_runtime_path(value: str) -> str:
    """Absolute paths are kept; relative paths are anchored at the repository root."""
    if os.path.isabs(value):
        return os.path.normpath(value)
    return os.path.normpath(os.path.join(REPO_ROOT, value))


def legacy_runtime_path(value: str) -> str:
    """Where the same relative config value resolved when the working directory was .automation."""
    return os.path.normpath(os.path.join(AUTOMATION_DIR, value))


def _count_state_rows(db_path: str) -> int:
    if not os.path.isfile(db_path):
        return 0
    with contextlib.closing(sqlite3.connect(db_path)) as conn:
        existing = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        total = 0
        for table in _STATE_TABLES:
            if table in existing:
                total += conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]
        return total


def plan_legacy_migration(canonical_db: str, legacy_db: str) -> dict:
    legacy_rows = _count_state_rows(legacy_db)
    canonical_rows = _count_state_rows(canonical_db)
    if legacy_rows and canonical_rows:
        action = "conflict"
    elif legacy_rows:
        action = "migrate"
    else:
        action = "nothing_to_migrate"
    return {
        "action": action,
        "legacy_db": legacy_db,
        "legacy_state_rows": legacy_rows,
        "canonical_db": canonical_db,
        "canonical_state_rows": canonical_rows,
    }


def _backup_sqlite(src: str, dst: str) -> None:
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    with contextlib.closing(sqlite3.connect(src)) as s, contextlib.closing(sqlite3.connect(dst)) as d:
        s.backup(d)


def apply_legacy_migration(plan: dict, legacy_logs: str, canonical_logs: str,
                           backup_dir: str, now: datetime | None = None) -> dict:
    if plan["action"] == "conflict":
        raise MigrationConflict(
            f"Both databases contain state (legacy rows={plan['legacy_state_rows']}, "
            f"canonical rows={plan['canonical_state_rows']}). Nothing was changed; merge manually."
        )
    if plan["action"] != "migrate":
        return {"action": plan["action"], "backups": [], "logs_copied": 0}

    stamp = (now or datetime.now()).strftime("%Y%m%dT%H%M%S")
    backups = []
    if os.path.isfile(plan["canonical_db"]):
        bak = os.path.join(backup_dir, f"canonical-state-{stamp}.db")
        _backup_sqlite(plan["canonical_db"], bak)
        backups.append(bak)
    legacy_bak = os.path.join(backup_dir, f"legacy-state-{stamp}.db")
    _backup_sqlite(plan["legacy_db"], legacy_bak)
    backups.append(legacy_bak)

    _backup_sqlite(plan["legacy_db"], plan["canonical_db"])

    copied = 0
    if os.path.isdir(legacy_logs):
        os.makedirs(canonical_logs, exist_ok=True)
        for name in sorted(os.listdir(legacy_logs)):
            dst = os.path.join(canonical_logs, name)
            if not os.path.exists(dst):
                shutil.copy2(os.path.join(legacy_logs, name), dst)
                copied += 1
    return {"action": "migrated", "backups": backups, "logs_copied": copied}
