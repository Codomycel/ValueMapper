"""Canonical runtime path resolution, legacy migration and cwd independence."""
import argparse
import os
import sqlite3
import sys
from datetime import datetime

import pytest

_AUTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _AUTO)

from core import runtime_paths as rp
import controller as ctrl


def _make_db(path, quota_rows=0):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path)
    conn.execute("CREATE TABLE quota_log (id INTEGER PRIMARY KEY, date_ist TEXT, "
                 "week_start TEXT, counter_type TEXT, task_id TEXT, recorded_at TEXT)")
    for i in range(quota_rows):
        conn.execute("INSERT INTO quota_log (date_ist, week_start, counter_type, task_id, recorded_at) "
                     "VALUES ('2026-12-25','2026-12-21','daily_analysis',?,'t')", (f"s{i}",))
    conn.commit()
    conn.close()


def _bytes(path):
    with open(path, "rb") as f:
        return f.read()


# ── Path resolution ───────────────────────────────────────────────────────────

def test_config_paths_identical_from_repo_root_and_automation_dir(monkeypatch):
    results = {}
    for label, cwd in (("root", rp.REPO_ROOT), ("automation", rp.AUTOMATION_DIR)):
        monkeypatch.chdir(cwd)
        cfg = ctrl.load_config()
        results[label] = (cfg["db_path"], cfg["lock_path"], cfg["log_dir"])
    assert results["root"] == results["automation"]
    db_path, lock_path, log_dir = results["root"]
    assert db_path == os.path.join(rp.REPO_ROOT, ".automation", "runtime", "state.db")
    assert lock_path == os.path.join(rp.REPO_ROOT, ".automation", "runtime", "controller.lock")
    assert log_dir == os.path.join(rp.REPO_ROOT, ".automation", "runtime", "logs")


@pytest.mark.parametrize("cwd", [rp.REPO_ROOT, rp.AUTOMATION_DIR])
def test_runtime_paths_never_duplicate_automation_prefix(monkeypatch, cwd):
    monkeypatch.chdir(cwd)
    cfg = ctrl.load_config()
    for key in ("db_path", "lock_path", "log_dir"):
        assert f"{os.sep}.automation{os.sep}.automation" not in cfg[key], key


def test_absolute_path_is_kept():
    absolute = os.path.abspath(os.path.join(rp.REPO_ROOT, "somewhere", "state.db"))
    assert rp.resolve_runtime_path(absolute) == absolute


def test_legacy_path_is_the_nested_location():
    assert rp.legacy_runtime_path(os.path.join(".automation", "runtime", "state.db")) == \
        os.path.join(rp.AUTOMATION_DIR, ".automation", "runtime", "state.db")


# ── Migration planning ────────────────────────────────────────────────────────

def test_plan_migrate_when_only_legacy_has_state(tmp_path):
    legacy = str(tmp_path / "legacy" / "state.db")
    canonical = str(tmp_path / "canon" / "state.db")
    _make_db(legacy, quota_rows=1)
    plan = rp.plan_legacy_migration(canonical, legacy)
    assert plan["action"] == "migrate"
    assert plan["legacy_state_rows"] == 1


def test_plan_conflict_when_both_hold_state(tmp_path):
    legacy = str(tmp_path / "legacy" / "state.db")
    canonical = str(tmp_path / "canon" / "state.db")
    _make_db(legacy, quota_rows=1)
    _make_db(canonical, quota_rows=1)
    assert rp.plan_legacy_migration(canonical, legacy)["action"] == "conflict"


def test_plan_nothing_when_no_legacy_state(tmp_path):
    plan = rp.plan_legacy_migration(str(tmp_path / "c.db"), str(tmp_path / "l.db"))
    assert plan["action"] == "nothing_to_migrate"


def test_conflict_refuses_and_leaves_files_byte_identical(tmp_path):
    legacy = str(tmp_path / "legacy" / "state.db")
    canonical = str(tmp_path / "canon" / "state.db")
    _make_db(legacy, quota_rows=1)
    _make_db(canonical, quota_rows=2)
    before_l, before_c = _bytes(legacy), _bytes(canonical)
    plan = rp.plan_legacy_migration(canonical, legacy)
    with pytest.raises(rp.MigrationConflict):
        rp.apply_legacy_migration(plan, str(tmp_path / "nologs"), str(tmp_path / "canonlogs"),
                                  str(tmp_path / "backups"))
    assert _bytes(legacy) == before_l
    assert _bytes(canonical) == before_c
    assert not os.path.exists(tmp_path / "backups")


def test_apply_backs_up_then_copies_and_preserves_quota(tmp_path):
    legacy = str(tmp_path / "legacy" / "state.db")
    canonical = str(tmp_path / "canon" / "state.db")
    backups = str(tmp_path / "canon" / "backups")
    _make_db(legacy, quota_rows=1)
    legacy_before = _bytes(legacy)
    plan = rp.plan_legacy_migration(canonical, legacy)

    result = rp.apply_legacy_migration(plan, str(tmp_path / "nologs"),
                                       str(tmp_path / "canon" / "logs"), backups,
                                       now=datetime(2026, 12, 25, 13, 0, 0))

    assert result["action"] == "migrated"
    assert len(result["backups"]) == 1 and os.path.isfile(result["backups"][0])
    assert _bytes(legacy) == legacy_before  # legacy untouched
    conn = sqlite3.connect(canonical)
    rows = conn.execute("SELECT date_ist, counter_type FROM quota_log").fetchall()
    conn.close()
    assert rows == [("2026-12-25", "daily_analysis")]


def test_apply_copies_logs_without_overwriting(tmp_path):
    legacy = str(tmp_path / "legacy" / "state.db")
    canonical = str(tmp_path / "canon" / "state.db")
    _make_db(legacy, quota_rows=1)
    legacy_logs = tmp_path / "legacy_logs"
    legacy_logs.mkdir()
    (legacy_logs / "controller-2026-12-25.jsonl").write_text("legacy\n")
    (legacy_logs / "controller-2026-12-24.jsonl").write_text("older\n")
    canon_logs = tmp_path / "canon_logs"
    canon_logs.mkdir()
    (canon_logs / "controller-2026-12-25.jsonl").write_text("canonical\n")

    plan = rp.plan_legacy_migration(canonical, legacy)
    result = rp.apply_legacy_migration(plan, str(legacy_logs), str(canon_logs),
                                       str(tmp_path / "canon" / "backups"))

    assert result["logs_copied"] == 1
    assert (canon_logs / "controller-2026-12-25.jsonl").read_text() == "canonical\n"
    assert (canon_logs / "controller-2026-12-24.jsonl").read_text() == "older\n"


# ── Command gating: plan by default, apply only on request ────────────────────

@pytest.fixture
def relocated_runtime(tmp_path, monkeypatch):
    repo = tmp_path / "repo"
    auto = repo / ".automation"
    monkeypatch.setattr(rp, "REPO_ROOT", str(repo))
    monkeypatch.setattr(rp, "AUTOMATION_DIR", str(auto))
    legacy = auto / ".automation" / "runtime" / "state.db"
    _make_db(str(legacy), quota_rows=1)
    cfg = {
        "db_path": str(auto / "runtime" / "state.db"),
        "log_dir": str(auto / "runtime" / "logs"),
        "lock_path": str(auto / "runtime" / "controller.lock"),
    }
    return cfg, legacy


def test_runtime_migrate_default_is_plan_only(relocated_runtime, capsys):
    cfg, legacy = relocated_runtime
    ctrl.cmd_runtime_migrate(argparse.Namespace(apply=False), cfg)
    assert not os.path.exists(cfg["db_path"])
    assert '"action": "migrate"' in capsys.readouterr().out


def test_runtime_migrate_apply_creates_canonical_state(relocated_runtime, capsys):
    cfg, legacy = relocated_runtime
    ctrl.cmd_runtime_migrate(argparse.Namespace(apply=True), cfg)
    assert os.path.isfile(cfg["db_path"])
    assert os.path.isfile(legacy)  # legacy preserved
