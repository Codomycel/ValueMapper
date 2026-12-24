"""Tests for context_builder: budget enforcement, exclusions, meaningful flag."""
import unittest.mock
import pytest

import core.context_builder as cb_mod
from core.context_builder import build_context, render_context, _assemble_under_budget

_BASE_CFG = {
    "feature_suggester": {
        "max_context_chars": 500,
        "git_lookback_days": 30,
        "excluded_path_prefixes": ["bin/", "obj/", ".automation/runtime/"],
        "excluded_extensions": [".dll", ".nupkg"],
    }
}

_LARGE_CFG = {
    "feature_suggester": {
        "max_context_chars": 100000,
        "git_lookback_days": 30,
        "excluded_path_prefixes": [],
        "excluded_extensions": [],
    }
}

_GIT_LOG = "abc1234 Fix the race condition in StaticMapper\ndef5678 Add nullable annotations"
_GIT_STAT = "ValueMapper/ValueMapperCore/ValueMapper.cs | 12 ++--\n 1 file changed"


def _patch_context(monkeypatch, git_log=_GIT_LOG, git_stat=_GIT_STAT,
                   claude_md="# CLAUDE", known_issues="# Issues"):
    def fake_git(args):
        cmd = " ".join(args)
        if "log" in cmd:
            return git_log
        if "diff" in cmd:
            return git_stat
        if "rev-parse" in cmd:
            return "abc1234"
        return ""

    def fake_read(path):
        if "CLAUDE.md" in path:
            return claude_md
        if "known-issues" in path:
            return known_issues
        if "module-map" in path:
            return "# Module Map"
        return "(file not found)"

    monkeypatch.setattr(cb_mod, "_git_cmd", fake_git)
    monkeypatch.setattr(cb_mod, "_read_file", fake_read)


def test_total_chars_within_budget(monkeypatch):
    _patch_context(monkeypatch)
    ctx = build_context(_BASE_CFG)
    assert ctx.total_chars <= _BASE_CFG["feature_suggester"]["max_context_chars"]


def test_is_meaningful_when_git_log_has_commits(monkeypatch):
    _patch_context(monkeypatch)
    ctx = build_context(_LARGE_CFG)
    assert ctx.is_meaningful is True


def test_is_not_meaningful_when_no_commits(monkeypatch):
    _patch_context(monkeypatch, git_log="")
    ctx = build_context(_LARGE_CFG)
    assert ctx.is_meaningful is False


def test_is_not_meaningful_when_no_recent_changes_placeholder(monkeypatch):
    _patch_context(monkeypatch, git_log="   ")  # whitespace only
    ctx = build_context(_LARGE_CFG)
    assert ctx.is_meaningful is False


def test_head_commit_captured(monkeypatch):
    _patch_context(monkeypatch)
    ctx = build_context(_LARGE_CFG)
    assert ctx.head_commit == "abc1234"


def test_excluded_path_filtered(monkeypatch):
    stat_with_excluded = "bin/Debug/out.dll | 1 +\nValueMapper.cs | 5 ++--"
    _patch_context(monkeypatch, git_stat=stat_with_excluded)
    # Use a config that actually declares bin/ as excluded
    cfg_with_exclusion = {
        "feature_suggester": {
            "max_context_chars": 100000,
            "git_lookback_days": 30,
            "excluded_path_prefixes": ["bin/"],
            "excluded_extensions": [".dll"],
        }
    }
    ctx = build_context(cfg_with_exclusion)
    rendered = render_context(ctx)
    assert "bin/Debug" not in rendered


def test_last_scan_commit_used_as_git_boundary(monkeypatch):
    captured = []

    def fake_git(args):
        captured.append(args)
        if "log" in args:
            return _GIT_LOG
        if "diff" in args:
            return _GIT_STAT
        if "rev-parse" in args:
            return "abc1234"
        return ""

    monkeypatch.setattr(cb_mod, "_git_cmd", fake_git)
    monkeypatch.setattr(cb_mod, "_read_file", lambda p: "content")
    build_context(_LARGE_CFG, last_scan_commit="deadbeef")
    log_calls = [a for a in captured if "log" in a]
    assert any("deadbeef..HEAD" in " ".join(c) for c in log_calls)


def test_no_last_commit_uses_lookback(monkeypatch):
    captured = []

    def fake_git(args):
        captured.append(args)
        if "log" in args:
            return _GIT_LOG
        if "diff" in args:
            return _GIT_STAT
        if "rev-parse" in args:
            return "abc1234"
        return ""

    monkeypatch.setattr(cb_mod, "_git_cmd", fake_git)
    monkeypatch.setattr(cb_mod, "_read_file", lambda p: "content")
    build_context(_LARGE_CFG, last_scan_commit=None)
    log_calls = [a for a in captured if "log" in a]
    assert any("--since" in " ".join(c) for c in log_calls)


def test_assemble_clips_last_section_to_fit():
    sections = [
        ("## A", "x" * 200),
        ("## B", "y" * 200),
    ]
    result, total = _assemble_under_budget(sections, max_chars=250)
    assert total <= 250
    assert len(result) >= 1


def test_render_context_joins_sections(monkeypatch):
    _patch_context(monkeypatch)
    ctx = build_context(_LARGE_CFG)
    rendered = render_context(ctx)
    assert "CLAUDE.md" in rendered or "Project Guide" in rendered
