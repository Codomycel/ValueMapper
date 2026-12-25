"""Regression tests for the controlled live suggestion pilot (suggest --pilot-suggest-once).

No test performs live inference: subprocess.run is replaced with fakes.
"""
import argparse
import json
import os
import subprocess
import sys

import pytest

_AUTO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _AUTO)

from core import claude_adapter as ca
from core.db import get_connection, init_schema, init_schema_v2, init_schema_v3, init_schema_v4, init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8
import controller as ctrl


_HELP_TEXT = "\n".join(ca._PILOT_REQUIRED_FLAGS)
_ENVELOPE = json.dumps({"type": "result", "is_error": False, "result": "[]", "num_turns": 1,
                        "duration_ms": 1200, "total_cost_usd": 0.01, "usage": {"input_tokens": 10}})
_AUTH_OK = json.dumps({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                       "subscriptionType": "team", "loginExpiresAt": "2099-01-01T00:00:00.000Z",
                       "email": "someone@example.com"})


def _completed(stdout="", returncode=0, stderr=""):
    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout=stdout, stderr=stderr)


def _fake_run_factory(calls, help_text=_HELP_TEXT, envelope=_ENVELOPE, auth=_AUTH_OK):
    def fake_run(cmd, **kwargs):
        calls.append((list(cmd), kwargs))
        if "--help" in cmd:
            return _completed(stdout=help_text)
        if cmd[1:3] == ["auth", "status"]:
            return _completed(stdout=auth)
        return _completed(stdout=envelope)
    return fake_run


# ── Executable discovery ──────────────────────────────────────────────────────

def test_resolve_prefers_path(monkeypatch, tmp_path):
    fake = tmp_path / "claude"
    fake.write_text("")
    monkeypatch.setattr(ca.shutil, "which", lambda name: str(fake))
    assert ca.resolve_claude_executable() == os.path.abspath(str(fake))


@pytest.mark.skipif(os.name != "nt", reason="native Windows install location")
def test_resolve_falls_back_to_native_windows_install(monkeypatch, tmp_path):
    native = tmp_path / ".local" / "bin"
    native.mkdir(parents=True)
    (native / "claude.exe").write_text("")
    monkeypatch.setattr(ca.shutil, "which", lambda name: None)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert ca.resolve_claude_executable() == os.path.abspath(str(native / "claude.exe"))


def test_resolve_returns_none_when_absent(monkeypatch, tmp_path):
    monkeypatch.setattr(ca.shutil, "which", lambda name: None)
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("HOME", str(tmp_path))
    assert ca.resolve_claude_executable() is None


def test_no_username_is_hardcoded():
    source = open(ca.__file__, encoding="utf-8").read()
    assert __import__("os").environ.get("USERNAME", "no-such-user") not in source


# ── Fail-closed CLI and auth verification ─────────────────────────────────────

def test_verify_pilot_cli_passes_with_all_flags(monkeypatch):
    monkeypatch.setattr(ca.subprocess, "run", _fake_run_factory([]))
    ca.verify_pilot_cli("claude")


def test_verify_pilot_cli_fails_when_flag_missing(monkeypatch):
    help_without_restricted = _HELP_TEXT.replace("--restricted", "")
    monkeypatch.setattr(ca.subprocess, "run", _fake_run_factory([], help_text=help_without_restricted))
    with pytest.raises(ca.PilotRestrictionError, match="--restricted"):
        ca.verify_pilot_cli("claude")


def test_verify_subscription_auth_accepts_team_login(monkeypatch):
    monkeypatch.setattr(ca.subprocess, "run", _fake_run_factory([]))
    info = ca.verify_subscription_auth("claude")
    assert info == {"authMethod": "claude.ai", "subscriptionType": "team"}
    assert "someone@example.com" not in json.dumps(info)


def test_verify_subscription_auth_rejects_api_key(monkeypatch):
    auth = json.dumps({"loggedIn": True, "authMethod": "api_key", "apiProvider": "firstParty",
                       "subscriptionType": "team"})
    monkeypatch.setattr(ca.subprocess, "run", _fake_run_factory([], auth=auth))
    with pytest.raises(ca.PilotRestrictionError, match="paid API fallback"):
        ca.verify_subscription_auth("claude")


def test_verify_subscription_auth_rejects_expired_login(monkeypatch):
    auth = json.dumps({"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty",
                       "subscriptionType": "team", "loginExpiresAt": "2000-01-01T00:00:00.000Z"})
    monkeypatch.setattr(ca.subprocess, "run", _fake_run_factory([], auth=auth))
    with pytest.raises(ca.PilotRestrictionError, match="expired"):
        ca.verify_subscription_auth("claude")


def test_verify_subscription_auth_rejects_logged_out(monkeypatch):
    auth = json.dumps({"loggedIn": False})
    monkeypatch.setattr(ca.subprocess, "run", _fake_run_factory([], auth=auth))
    with pytest.raises(ca.PilotRestrictionError, match="not logged in"):
        ca.verify_subscription_auth("claude")


# ── Subprocess argument regression ────────────────────────────────────────────

def _invoke_pilot(monkeypatch, envelope=_ENVELOPE, returncode=0, prompt="PROMPT TEXT"):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((list(cmd), kwargs))
        return _completed(stdout=envelope, returncode=returncode)

    monkeypatch.setattr(ca.subprocess, "run", fake_run)
    adapter = ca.PilotClaudeAdapter("C:/fake/claude.exe")
    result = adapter.invoke(prompt, "haiku", 1)
    return adapter, result, calls


def test_pilot_command_disables_tools_mcp_and_sessions(monkeypatch):
    _, _, calls = _invoke_pilot(monkeypatch)
    cmd, kwargs = calls[0]
    assert cmd[0] == "C:/fake/claude.exe"
    assert cmd[cmd.index("--model") + 1] == "haiku"
    assert cmd[cmd.index("--tools") + 1] == ""
    assert "--restricted" in cmd
    assert "--disable-slash-commands" in cmd
    assert cmd[cmd.index("--mcp-config") + 1] == '{"mcpServers":{}}'
    assert "--strict-mcp-config" in cmd
    assert "--no-session-persistence" in cmd
    assert cmd[cmd.index("--output-format") + 1] == "json"
    assert cmd[cmd.index("--permission-prompts") + 1] == "none"
    assert cmd[cmd.index("--disallowedTools") + 1] == "mcp__*"
    assert "--safe-mode" in cmd
    assert "--bare" not in cmd  # --bare accepts only ANTHROPIC_API_KEY auth; Team login would fail


def test_pilot_passes_no_turn_flag_and_no_prompt_in_argv(monkeypatch):
    _, _, calls = _invoke_pilot(monkeypatch, prompt="SECRET-PROMPT-BODY")
    cmd, kwargs = calls[0]
    assert "--max-turns" not in cmd
    assert not any("SECRET-PROMPT-BODY" in part for part in cmd)
    assert kwargs["input"] == "SECRET-PROMPT-BODY"


def test_pilot_runs_in_temp_dir_outside_repo(monkeypatch):
    _, _, calls = _invoke_pilot(monkeypatch)
    _, kwargs = calls[0]
    repo = os.path.dirname(_AUTO)
    assert not os.path.abspath(kwargs["cwd"]).startswith(os.path.abspath(repo))
    assert not os.path.exists(kwargs["cwd"])  # cleaned up after the call


def test_pilot_strips_paid_and_github_credentials_from_env(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-should-not-pass")
    monkeypatch.setenv("GH_TOKEN", "ghp-should-not-pass")
    _, _, calls = _invoke_pilot(monkeypatch)
    _, kwargs = calls[0]
    assert "ANTHROPIC_API_KEY" not in kwargs["env"]
    assert "GH_TOKEN" not in kwargs["env"]


def test_pilot_unwraps_envelope_result_for_validator(monkeypatch):
    _, result, _ = _invoke_pilot(monkeypatch)
    assert result.is_success
    assert result.stdout == "[]"
    assert result.meta["num_turns"] == 1


def test_pilot_rejects_multi_turn_response(monkeypatch):
    env = json.dumps({"is_error": False, "result": "[]", "num_turns": 3})
    _, result, _ = _invoke_pilot(monkeypatch, envelope=env)
    assert not result.is_success
    assert "turns" in result.error_msg


def test_pilot_fails_closed_on_non_json_output(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append(cmd)
        return _completed(stdout="plain text, not json")

    monkeypatch.setattr(ca.subprocess, "run", fake_run)
    result = ca.PilotClaudeAdapter("claude").invoke("p", "haiku", 1)
    assert not result.is_success


def test_pilot_reports_error_envelope(monkeypatch):
    env = json.dumps({"is_error": True, "result": "rate limit reached"})
    _, result, _ = _invoke_pilot(monkeypatch, envelope=env, returncode=1)
    assert not result.is_success
    assert result.is_rate_limited()


def test_pilot_allows_exactly_one_invocation(monkeypatch):
    _, _, _ = _invoke_pilot(monkeypatch)
    adapter = ca.PilotClaudeAdapter("claude")
    monkeypatch.setattr(ca.subprocess, "run", lambda cmd, **kw: _completed(stdout=_ENVELOPE))
    adapter.invoke("p", "haiku", 1)
    with pytest.raises(ca.PilotRestrictionError, match="exactly one"):
        adapter.invoke("p", "haiku", 1)


@pytest.mark.parametrize("model,turns", [("sonnet", 1), ("haiku", 2), ("haiku", 6)])
def test_pilot_rejects_wrong_model_or_turns(model, turns):
    adapter = ca.PilotClaudeAdapter("claude")
    with pytest.raises(ca.PilotRestrictionError):
        adapter.invoke("p", model, turns)
    assert adapter.calls == 0


# ── Config overrides ──────────────────────────────────────────────────────────

def test_pilot_config_overrides_copy_not_original():
    cfg = {"dry_run": True, "feature_suggester": {"model": "opus", "max_turns": 6,
                                                  "max_context_chars": 20000}}
    pilot = ctrl._pilot_config(cfg)
    assert pilot["dry_run"] is False
    assert pilot["feature_suggester"]["model"] == "haiku"
    assert pilot["feature_suggester"]["max_turns"] == 1
    assert pilot["feature_suggester"]["max_context_chars"] == 8000
    assert cfg["dry_run"] is True
    assert cfg["feature_suggester"]["model"] == "opus"


def test_pilot_config_keeps_smaller_context_limit():
    cfg = {"dry_run": True, "feature_suggester": {"max_context_chars": 3000}}
    assert ctrl._pilot_config(cfg)["feature_suggester"]["max_context_chars"] == 3000


# ── Command gating ────────────────────────────────────────────────────────────

@pytest.fixture
def pilot_env(tmp_path, monkeypatch):
    conn = get_connection(str(tmp_path / "state.db"))
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
               init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8):
        fn(conn)
    cfg = {
        "dry_run": True,
        "db_path": str(tmp_path / "state.db"),
        "lock_path": str(tmp_path / "ctrl.lock"),
        "log_dir": str(tmp_path / "logs"),
        "feature_suggester": {"max_daily_sessions": 1},
        "circuit_breaker": {"max_consecutive_failures": 3, "rate_limit_error_patterns": []},
    }
    monkeypatch.delenv("AUTOMATION_DRY_RUN", raising=False)
    monkeypatch.setattr(ctrl, "_check_emergency_stop", lambda: None)
    yield conn, cfg
    conn.close()


def _pilot_args():
    return argparse.Namespace(pilot_suggest_once=True, trigger=None)


def test_pilot_refused_when_env_dry_run_set(pilot_env, monkeypatch, capsys):
    conn, cfg = pilot_env
    monkeypatch.setenv("AUTOMATION_DRY_RUN", "1")
    monkeypatch.setattr(ctrl.fs_mod, "run_daily_suggestion", lambda *a, **k: pytest.fail("must not run"))
    with pytest.raises(SystemExit):
        ctrl.cmd_suggest(_pilot_args(), cfg)
    assert "refusing" in capsys.readouterr().err


def test_pilot_fails_before_quota_when_cli_missing(pilot_env, monkeypatch, capsys):
    conn, cfg = pilot_env
    monkeypatch.setattr(ctrl.claude_mod, "resolve_claude_executable", lambda: None)
    monkeypatch.setattr(ctrl.fs_mod, "run_daily_suggestion", lambda *a, **k: pytest.fail("must not run"))
    with pytest.raises(SystemExit):
        ctrl.cmd_suggest(_pilot_args(), cfg)
    assert "No quota slot was consumed" in capsys.readouterr().err


def test_pilot_fails_before_quota_when_restrictions_unverifiable(pilot_env, monkeypatch, capsys):
    conn, cfg = pilot_env
    monkeypatch.setattr(ctrl.claude_mod, "resolve_claude_executable", lambda: "claude")
    monkeypatch.setattr(ca.subprocess, "run", _fake_run_factory([], help_text="no flags here"))
    monkeypatch.setattr(ctrl.fs_mod, "run_daily_suggestion", lambda *a, **k: pytest.fail("must not run"))
    with pytest.raises(SystemExit):
        ctrl.cmd_suggest(_pilot_args(), cfg)
    assert "cannot enforce pilot restrictions" in capsys.readouterr().err


def test_pilot_passes_overridden_config_and_pilot_adapter(pilot_env, monkeypatch, capsys):
    conn, cfg = pilot_env
    monkeypatch.setattr(ctrl.claude_mod, "resolve_claude_executable", lambda: "claude")
    monkeypatch.setattr(ca.subprocess, "run", _fake_run_factory([]))
    seen = {}

    def fake_session(conn_, cfg_, claude_adapter=None, github_adapter=None):
        seen["cfg"] = cfg_
        seen["adapter"] = claude_adapter
        seen["github"] = github_adapter
        return {"status": "blocked", "error": "stub"}

    monkeypatch.setattr(ctrl.fs_mod, "run_daily_suggestion", fake_session)
    with pytest.raises(SystemExit):
        ctrl.cmd_suggest(_pilot_args(), cfg)
    assert seen["cfg"]["dry_run"] is False
    assert isinstance(seen["adapter"], ca.PilotClaudeAdapter)
    assert seen["github"].__class__.__name__ == "GhCliAdapter"
    assert cfg["dry_run"] is True


def test_plain_suggest_still_uses_mock_adapters(pilot_env, monkeypatch):
    conn, cfg = pilot_env
    seen = {}

    def fake_session(conn_, cfg_, claude_adapter=None, github_adapter=None):
        seen["adapter"] = claude_adapter
        return {"status": "dry_run"}

    monkeypatch.setattr(ctrl.fs_mod, "run_daily_suggestion", fake_session)
    ctrl.cmd_suggest(argparse.Namespace(pilot_suggest_once=False, trigger=None), cfg)
    assert isinstance(seen["adapter"], ca.MockClaudeAdapter)
