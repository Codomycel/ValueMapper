"""Tests for scope_guard — git commands monkeypatched; real filesystem for path checks."""
import os
import sys
import types
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from core import scope_guard as sg_mod
from core.scope_guard import (
    ChangedFile,
    ScopeResult,
    _is_allowed,
    _is_protected,
    _parse_nul_list,
    _parse_porcelain_v1_nul,
    check_scope,
    get_changed_files,
    validate_config,
)

_ALLOWED = ["ValueMapper/ValueMapperCore/", "ValueMapper/UnitTestXUnitNet6/"]
_PROTECTED = [".github/", ".automation/", "install.cmd", "*.csproj", "*.sln",
              "Directory.Build.props", "NuGet.Config"]


# ── validate_config (pre-execution) ──────────────────────────────────────────

def test_validate_config_ok():
    cfg = {"impl_runner": {"allowed_impl_paths": _ALLOWED, "protected_paths": _PROTECTED}}
    assert validate_config(cfg) == []


def test_validate_config_empty_allowed_errors():
    cfg = {"impl_runner": {"allowed_impl_paths": [], "protected_paths": []}}
    errors = validate_config(cfg)
    assert any("empty" in e for e in errors)


def test_validate_config_absolute_allowed_path_errors():
    cfg = {"impl_runner": {"allowed_impl_paths": ["/absolute/path"], "protected_paths": []}}
    errors = validate_config(cfg)
    assert any("relative" in e for e in errors)


def test_validate_config_dotdot_allowed_path_errors():
    cfg = {"impl_runner": {"allowed_impl_paths": ["../outside"], "protected_paths": []}}
    errors = validate_config(cfg)
    assert any(".." in e for e in errors)


# ── NUL-delimited parsing ─────────────────────────────────────────────────────

def test_parse_nul_list_basic():
    output = "file a.cs\x00file b.cs\x00"
    result = _parse_nul_list(output)
    assert result == ["file a.cs", "file b.cs"]


def test_parse_nul_list_handles_bytes():
    output = b"file a.cs\x00file b.cs\x00"
    result = _parse_nul_list(output)
    assert result == ["file a.cs", "file b.cs"]


def test_parse_porcelain_modified():
    output = " M ValueMapper/ValueMapperCore/ValueMapper.cs\x00"
    files = _parse_porcelain_v1_nul(output)
    assert len(files) == 1
    assert files[0].path == "ValueMapper/ValueMapperCore/ValueMapper.cs"
    assert files[0].old_path is None


def test_parse_porcelain_renamed():
    output = "R  new/name.cs\x00old/name.cs\x00"
    files = _parse_porcelain_v1_nul(output)
    assert len(files) == 1
    assert files[0].path == "new/name.cs"
    assert files[0].old_path == "old/name.cs"


def test_parse_porcelain_untracked():
    output = "?? ValueMapper/UnitTestXUnitNet6/NewTest.cs\x00"
    files = _parse_porcelain_v1_nul(output)
    assert len(files) == 1
    assert files[0].status == "??"


def test_parse_porcelain_handles_spaces_in_names():
    output = " M ValueMapper/ValueMapperCore/My Mapper.cs\x00"
    files = _parse_porcelain_v1_nul(output)
    assert files[0].path == "ValueMapper/ValueMapperCore/My Mapper.cs"


# ── _is_protected ─────────────────────────────────────────────────────────────

def test_github_dir_protected():
    assert _is_protected(".github/workflows/build.yml", _PROTECTED)


def test_automation_dir_protected():
    assert _is_protected(".automation/config.json", _PROTECTED)


def test_install_cmd_protected():
    assert _is_protected("install.cmd", _PROTECTED)


def test_csproj_glob_protected():
    assert _is_protected("ValueMapper/ValueMapperCore/ValueMapper.csproj", _PROTECTED)


def test_sln_glob_protected():
    assert _is_protected("ValueMapper/ValueMapper.sln", _PROTECTED)


def test_allowed_path_not_protected():
    assert not _is_protected("ValueMapper/ValueMapperCore/ValueMapper.cs", _PROTECTED)


# ── check_scope ───────────────────────────────────────────────────────────────

def test_allowed_file_ok(tmp_path):
    result = check_scope(
        [ChangedFile("ValueMapper/ValueMapperCore/ValueMapper.cs", "M")],
        _ALLOWED, _PROTECTED, str(tmp_path),
    )
    assert result.ok
    assert not result.violations


def test_file_outside_allowed_is_violation(tmp_path):
    result = check_scope(
        [ChangedFile("README.md", "M")],
        _ALLOWED, _PROTECTED, str(tmp_path),
    )
    assert not result.ok
    assert "README.md" in result.violations


def test_protected_file_hit(tmp_path):
    result = check_scope(
        [ChangedFile(".github/workflows/build.yml", "M")],
        _ALLOWED, _PROTECTED, str(tmp_path),
    )
    assert not result.ok
    assert ".github/workflows/build.yml" in result.protected_hits


def test_rename_validates_both_paths(tmp_path):
    # old path is in allowed, new path is in allowed → ok
    result = check_scope(
        [ChangedFile("ValueMapper/ValueMapperCore/New.cs", "R",
                     old_path="ValueMapper/ValueMapperCore/Old.cs")],
        _ALLOWED, _PROTECTED, str(tmp_path),
    )
    assert result.ok


def test_rename_old_path_outside_allowed_violation(tmp_path):
    result = check_scope(
        [ChangedFile("ValueMapper/ValueMapperCore/New.cs", "R",
                     old_path="README.md")],
        _ALLOWED, _PROTECTED, str(tmp_path),
    )
    assert not result.ok
    assert "README.md" in result.violations


def test_path_traversal_detected(tmp_path):
    result = check_scope(
        [ChangedFile("../../../etc/passwd", "M")],
        _ALLOWED, _PROTECTED, str(tmp_path),
    )
    assert not result.ok
    assert result.path_traversal_hits


def test_empty_changed_files_is_empty_implementation(tmp_path):
    result = check_scope([], _ALLOWED, _PROTECTED, str(tmp_path))
    assert not result.ok
    assert result.empty_implementation


def test_csproj_blocked(tmp_path):
    result = check_scope(
        [ChangedFile("ValueMapper/ValueMapperCore/ValueMapper.csproj", "M")],
        _ALLOWED, _PROTECTED, str(tmp_path),
    )
    assert not result.ok
    assert result.protected_hits


# ── get_changed_files with mocked git ────────────────────────────────────────

def test_get_changed_files_combines_diff_and_status(tmp_path, monkeypatch):
    def fake_git(args, cwd=None):
        r = types.SimpleNamespace(returncode=0, stdout=b"", stderr=b"")
        if args[0] == "diff":
            r.stdout = b"ValueMapper/ValueMapperCore/ValueMapper.cs\x00"
        elif args[0] == "status":
            r.stdout = b"?? ValueMapper/UnitTestXUnitNet6/NewTest.cs\x00"
        return r

    monkeypatch.setattr(sg_mod, "_git_cmd", fake_git)
    files = get_changed_files(str(tmp_path), "abc1234")
    paths = {cf.path for cf in files}
    assert "ValueMapper/ValueMapperCore/ValueMapper.cs" in paths
    assert "ValueMapper/UnitTestXUnitNet6/NewTest.cs" in paths
