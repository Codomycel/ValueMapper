"""SQLite schema, connection helper, and startup recovery."""
import os
import sqlite3

_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
    task_id     TEXT PRIMARY KEY,
    title       TEXT NOT NULL,
    task_type   TEXT NOT NULL,
    risk_level  TEXT NOT NULL,
    status      TEXT NOT NULL,
    created_at  TEXT NOT NULL,
    updated_at  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempts (
    attempt_id   TEXT PRIMARY KEY,
    task_id      TEXT NOT NULL REFERENCES tasks(task_id),
    attempt_num  INTEGER NOT NULL,
    is_retry     INTEGER NOT NULL,
    started_at   TEXT NOT NULL,
    completed_at TEXT,
    outcome      TEXT
);

CREATE TABLE IF NOT EXISTS quota_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    date_ist      TEXT NOT NULL,
    week_start    TEXT NOT NULL,
    counter_type  TEXT NOT NULL,
    task_id       TEXT NOT NULL,
    recorded_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS circuit_breaker (
    id             INTEGER PRIMARY KEY DEFAULT 1,
    state          TEXT NOT NULL DEFAULT 'closed',
    opened_at      TEXT,
    failure_count  INTEGER NOT NULL DEFAULT 0,
    last_error     TEXT
);

CREATE TABLE IF NOT EXISTS controller_meta (
    key   TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""

_SEED_CB = "INSERT OR IGNORE INTO circuit_breaker (id, state, failure_count) VALUES (1, 'closed', 0)"
_SEED_META = [
    ("INSERT OR IGNORE INTO controller_meta (key, value) VALUES ('paused', 'false')"),
    ("INSERT OR IGNORE INTO controller_meta (key, value) VALUES ('schema_version', '1')"),
]


def get_connection(db_path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(db_path)), exist_ok=True)
    conn = sqlite3.connect(db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(_SCHEMA)
    conn.execute(_SEED_CB)
    for stmt in _SEED_META:
        conn.execute(stmt)
    conn.commit()


_SCHEMA_V2 = """
CREATE TABLE IF NOT EXISTS suggestion_sessions (
    session_id        TEXT PRIMARY KEY,
    week_start        TEXT NOT NULL,
    status            TEXT NOT NULL,
    scan_commit       TEXT,
    suggestion_count  INTEGER DEFAULT 0,
    started_at        TEXT NOT NULL,
    completed_at      TEXT
);

CREATE TABLE IF NOT EXISTS suggestions (
    fingerprint          TEXT PRIMARY KEY,
    session_id           TEXT NOT NULL REFERENCES suggestion_sessions(session_id),
    week_start           TEXT NOT NULL,
    title                TEXT NOT NULL,
    category             TEXT NOT NULL,
    problem              TEXT NOT NULL,
    solution             TEXT NOT NULL,
    user_benefit         TEXT NOT NULL,
    evidence             TEXT NOT NULL,
    affected_modules     TEXT NOT NULL,
    priority             TEXT NOT NULL,
    complexity           TEXT NOT NULL,
    acceptance_criteria  TEXT NOT NULL,
    status               TEXT NOT NULL DEFAULT 'pending_approval',
    github_issue_number  INTEGER,
    created_at           TEXT NOT NULL
);
"""


def init_schema_v2(conn: sqlite3.Connection) -> None:
    """Idempotent Phase 5 migration. Safe to run against Phase 4 databases."""
    conn.executescript(_SCHEMA_V2)
    conn.commit()


_SCHEMA_V3 = """
CREATE TABLE IF NOT EXISTS bugs (
    bug_id           TEXT PRIMARY KEY,
    source           TEXT NOT NULL,
    classification   TEXT NOT NULL,
    severity         TEXT NOT NULL,
    title            TEXT NOT NULL,
    description      TEXT NOT NULL,
    file_path        TEXT,
    evidence         TEXT NOT NULL,
    status           TEXT NOT NULL DEFAULT 'pending_approval',
    task_id          TEXT,
    created_at       TEXT NOT NULL,
    updated_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS worktrees (
    worktree_id  TEXT PRIMARY KEY,
    task_id      TEXT NOT NULL,
    path         TEXT NOT NULL,
    branch       TEXT NOT NULL,
    base_commit  TEXT NOT NULL,
    created_at   TEXT NOT NULL,
    removed_at   TEXT
);

CREATE TABLE IF NOT EXISTS pr_drafts (
    draft_id      TEXT PRIMARY KEY,
    task_id       TEXT NOT NULL,
    attempt_id    TEXT NOT NULL,
    title         TEXT NOT NULL,
    body          TEXT NOT NULL,
    changed_files TEXT NOT NULL,
    build_summary TEXT NOT NULL,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS attempt_diagnostics (
    attempt_id   TEXT PRIMARY KEY,
    build_stdout TEXT,
    build_stderr TEXT,
    test_stdout  TEXT,
    test_stderr  TEXT,
    scope_issues TEXT,
    recorded_at  TEXT NOT NULL
);
"""


def init_schema_v3(conn: sqlite3.Connection) -> None:
    """Idempotent Phase 6 migration. Safe to run against Phase 4/5 databases."""
    conn.executescript(_SCHEMA_V3)
    conn.commit()


_SCHEMA_V4 = """
CREATE TABLE IF NOT EXISTS suggestion_tasks (
    fingerprint  TEXT PRIMARY KEY REFERENCES suggestions(fingerprint),
    task_id      TEXT NOT NULL,
    created_at   TEXT NOT NULL
);
"""


def init_schema_v4(conn: sqlite3.Connection) -> None:
    """Idempotent Phase 7 migration. Safe to run against Phase 4/5/6 databases."""
    conn.executescript(_SCHEMA_V4)
    conn.commit()


_SCHEMA_V5 = """
CREATE TABLE IF NOT EXISTS reviews (
    review_id        TEXT PRIMARY KEY,
    diff_fingerprint TEXT NOT NULL,
    task_id          TEXT,
    base_commit      TEXT,
    policy_hash      TEXT NOT NULL DEFAULT '',
    risk_level       TEXT NOT NULL,
    result           TEXT,
    findings         TEXT,
    diagnostics      TEXT,
    skipped          INTEGER NOT NULL DEFAULT 0,
    model            TEXT,
    turns_used       INTEGER,
    created_at       TEXT NOT NULL,
    completed_at     TEXT,
    invalidated_at   TEXT
);

CREATE TABLE IF NOT EXISTS pr_review_gates (
    draft_id      TEXT PRIMARY KEY,
    review_status TEXT NOT NULL DEFAULT 'review_pending',
    review_id     TEXT,
    updated_at    TEXT NOT NULL
);
"""


def init_schema_v5(conn: sqlite3.Connection) -> None:
    """Idempotent Phase 8 migration. Safe to run against Phase 4–7 databases."""
    conn.executescript(_SCHEMA_V5)
    conn.commit()


_SCHEMA_V6 = """
CREATE TABLE IF NOT EXISTS execution_log (
    log_id         TEXT PRIMARY KEY,
    command        TEXT NOT NULL,
    trigger_source TEXT NOT NULL DEFAULT 'manual',
    task_id        TEXT,
    outcome        TEXT,
    detail         TEXT,
    recorded_at    TEXT NOT NULL
);
"""


def init_schema_v6(conn: sqlite3.Connection) -> None:
    """Idempotent Phase 9.2 migration. Adds execution_log for trigger tracking."""
    conn.executescript(_SCHEMA_V6)
    conn.commit()


_SCHEMA_V7 = """
CREATE TABLE IF NOT EXISTS pr_publications (
    publication_id  TEXT PRIMARY KEY,
    draft_id        TEXT NOT NULL UNIQUE,
    task_id         TEXT NOT NULL,
    branch          TEXT NOT NULL,
    base_branch     TEXT NOT NULL DEFAULT 'main',
    pr_number       INTEGER,
    pr_url          TEXT,
    status          TEXT NOT NULL DEFAULT 'pending',
    diff_fingerprint TEXT,
    commit_sha      TEXT,
    published_at    TEXT,
    error           TEXT,
    created_at      TEXT NOT NULL,
    updated_at      TEXT NOT NULL
);
"""


def init_schema_v7(conn: sqlite3.Connection) -> None:
    """Idempotent Phase 9.3 migration. Adds pr_publications and exit-code columns."""
    conn.executescript(_SCHEMA_V7)
    # Add exit-code columns to attempt_diagnostics (idempotent via try/except)
    for col_def in (
        "ALTER TABLE attempt_diagnostics ADD COLUMN build_exit_code INTEGER",
        "ALTER TABLE attempt_diagnostics ADD COLUMN test_exit_code INTEGER",
    ):
        try:
            conn.execute(col_def)
        except Exception:
            pass  # column already exists
    conn.commit()


def init_schema_v8(conn: sqlite3.Connection) -> None:
    """Suggestion-session outcome counters. Idempotent; adds columns via try/except."""
    for col_def in (
        "ALTER TABLE suggestion_sessions ADD COLUMN outcome TEXT",
        "ALTER TABLE suggestion_sessions ADD COLUMN response_chars INTEGER",
        "ALTER TABLE suggestion_sessions ADD COLUMN suggestions_parsed INTEGER",
        "ALTER TABLE suggestion_sessions ADD COLUMN suggestions_skipped INTEGER",
    ):
        try:
            conn.execute(col_def)
        except Exception:
            pass  # column already exists
    conn.commit()


_SCHEMA_V9 = """
CREATE TABLE IF NOT EXISTS proposed_patches (
    patch_id         TEXT PRIMARY KEY,
    task_id          TEXT NOT NULL REFERENCES tasks(task_id),
    diff_text        TEXT NOT NULL,
    scope_ok         INTEGER NOT NULL DEFAULT 0,
    risk_level       TEXT NOT NULL,
    scope_violations TEXT,
    scope_protected  TEXT,
    meta_json        TEXT,
    created_at       TEXT NOT NULL
);
"""


def init_schema_v9(conn: sqlite3.Connection) -> None:
    """Impl pilot patch storage. Idempotent."""
    conn.executescript(_SCHEMA_V9)
    conn.commit()


_SCHEMA_V10 = """
CREATE TABLE IF NOT EXISTS github_issue_records (
    record_id    TEXT PRIMARY KEY,
    source_type  TEXT NOT NULL,
    source_id    TEXT NOT NULL,
    fingerprint  TEXT NOT NULL,
    issue_number INTEGER,
    issue_url    TEXT,
    repo         TEXT NOT NULL DEFAULT 'Codomycel/ValueMapper',
    status       TEXT NOT NULL,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS task_admission_records (
    record_id    TEXT PRIMARY KEY,
    source_type  TEXT NOT NULL,
    source_id    TEXT NOT NULL,
    task_id      TEXT,
    decision     TEXT NOT NULL,
    reason       TEXT,
    created_at   TEXT NOT NULL
);
"""


def init_schema_v10(conn: sqlite3.Connection) -> None:
    """Idempotent. Adds github_issue_records and task_admission_records tables."""
    conn.executescript(_SCHEMA_V10)
    conn.commit()


_SCHEMA_V11 = """
CREATE TABLE IF NOT EXISTS candidate_branches (
    branch_id     TEXT PRIMARY KEY,
    task_id       TEXT NOT NULL REFERENCES tasks(task_id),
    patch_id      TEXT NOT NULL,
    branch_name   TEXT NOT NULL,
    commit_sha    TEXT,
    pushed_at     TEXT,
    ci_status     TEXT NOT NULL DEFAULT 'pending',
    ci_checked_at TEXT,
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS merge_records (
    merge_id       TEXT PRIMARY KEY,
    task_id        TEXT NOT NULL,
    pr_number      INTEGER NOT NULL,
    reviewer_login TEXT NOT NULL,
    merge_sha      TEXT,
    linked_issue   INTEGER,
    issue_closed   INTEGER NOT NULL DEFAULT 0,
    status         TEXT NOT NULL,
    created_at     TEXT NOT NULL
);
"""


def init_schema_v11(conn: sqlite3.Connection) -> None:
    """Idempotent. Adds candidate_branches and merge_records tables."""
    conn.executescript(_SCHEMA_V11)
    conn.commit()


def recover_incomplete_attempts(conn: sqlite3.Connection) -> int:
    """Mark attempts that never completed as 'interrupted'. Returns count updated."""
    cur = conn.execute(
        "UPDATE attempts SET completed_at=started_at, outcome='interrupted' "
        "WHERE completed_at IS NULL AND outcome IS NULL"
    )
    conn.commit()
    return cur.rowcount
