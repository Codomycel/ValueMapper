"""Tests for preflight.py — pre-activation check module."""
import os
import sys
import tempfile
import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
import preflight as pf


# ── CheckResult dataclass ──────────────────────────────────────────────────────

def test_check_result_fields():
    r = pf.CheckResult("test_name", "pass", "detail here")
    assert r.name == "test_name"
    assert r.status == "pass"
    assert r.detail == "detail here"


# ── Individual checks ──────────────────────────────────────────────────────────

def test_check_python_pass():
    r = pf.check_python()
    assert r.name == "python"
    # Running test requires Python ≥ 3.11
    assert r.status in ("pass", "fail")


def test_check_python_returns_check_result():
    r = pf.check_python()
    assert isinstance(r, pf.CheckResult)


def test_check_git_returns_check_result():
    r = pf.check_git()
    assert isinstance(r, pf.CheckResult)
    assert r.name == "git"
    assert r.status in ("pass", "fail")


def test_check_dotnet_structure():
    r = pf.check_dotnet()
    assert isinstance(r, pf.CheckResult)
    assert r.name == "dotnet"
    assert r.status in ("pass", "warn", "fail")


def test_check_claude_isolation_always_warn():
    """Preflight must NEVER claim isolation is verified."""
    r = pf.check_claude_isolation()
    assert r.status == "warn"
    # Must mention that isolation cannot be verified
    assert "cannot be verified" in r.detail.lower() or "cannot verify" in r.detail.lower()


def test_check_isolation_flags_safe_defaults():
    cfg = {
        "impl_runner": {"isolation_verified": False},
        "code_reviewer": {"isolation_verified": False},
    }
    r = pf.check_isolation_flags(cfg)
    assert r.status == "pass"
    assert r.name == "isolation_flags"


def test_check_isolation_flags_warns_when_true():
    cfg = {
        "impl_runner": {"isolation_verified": True},
        "code_reviewer": {"isolation_verified": False},
    }
    r = pf.check_isolation_flags(cfg)
    assert r.status == "warn"


def test_check_dry_run_pass():
    cfg = {"dry_run": True}
    r = pf.check_dry_run(cfg)
    assert r.status == "pass"


def test_check_dry_run_warn_when_false():
    cfg = {"dry_run": False}
    r = pf.check_dry_run(cfg)
    assert r.status == "warn"


def test_check_config_paths_writable():
    with tempfile.TemporaryDirectory() as tmpdir:
        cfg = {
            "db_path": os.path.join(tmpdir, "sub", "controller.db"),
            "lock_path": os.path.join(tmpdir, "sub", "controller.lock"),
            "log_dir": os.path.join(tmpdir, "logs"),
        }
        r = pf.check_config_paths(cfg)
        assert r.status in ("pass", "fail")
        assert isinstance(r, pf.CheckResult)


# ── run_preflight ──────────────────────────────────────────────────────────────

def test_run_preflight_returns_list():
    cfg = {
        "dry_run": True,
        "impl_runner": {"isolation_verified": False, "worktree_base": "../automation-worktrees"},
        "code_reviewer": {"isolation_verified": False},
        "db_path": "controller.db",
        "lock_path": "controller.lock",
        "log_dir": "logs",
    }
    results = pf.run_preflight(cfg)
    assert isinstance(results, list)
    assert len(results) > 0


def test_run_preflight_all_check_results():
    cfg = {
        "dry_run": True,
        "impl_runner": {"isolation_verified": False, "worktree_base": "../automation-worktrees"},
        "code_reviewer": {"isolation_verified": False},
        "db_path": "controller.db",
        "lock_path": "controller.lock",
        "log_dir": "logs",
    }
    results = pf.run_preflight(cfg)
    for r in results:
        assert isinstance(r, pf.CheckResult)
        assert r.status in ("pass", "warn", "fail")


def test_run_preflight_subset():
    cfg = {"dry_run": True}
    results = pf.run_preflight(cfg, checks=["dry_run"])
    assert len(results) == 1
    assert results[0].name == "dry_run"


def test_run_preflight_unknown_check_returns_fail():
    cfg = {}
    results = pf.run_preflight(cfg, checks=["nonexistent_check"])
    assert len(results) == 1
    assert results[0].status == "fail"


def test_run_preflight_never_raises():
    """run_preflight must absorb all exceptions."""
    cfg = {}  # missing keys — should not raise
    try:
        results = pf.run_preflight(cfg)
        for r in results:
            assert r.status in ("pass", "warn", "fail")
    except Exception as exc:
        pytest.fail(f"run_preflight raised: {exc}")
