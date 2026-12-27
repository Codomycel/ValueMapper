"""Regression: run-queue spent the whole daily quota on already-fixed tasks."""
import json

import pytest

from core import impl_pilot as ip
from core.claude_adapter import MockClaudeAdapter
from core.db import (
    get_connection, init_schema, init_schema_v2, init_schema_v3, init_schema_v4,
    init_schema_v5, init_schema_v6, init_schema_v7, init_schema_v8, init_schema_v9,
    init_schema_v10,
)
from core.diagnostic_parser import parse_known_issues
from core.staleness import check_staleness, known_issue_stale_reason
from core.task import count_attempts, get_task, submit_task

TITLE = "Non-atomic cache invalidation in `StaticMapper.GetMap()`"
KNOWN_ISSUES = """# Known Issues

## Issue 2 — {title}

**Classification**: Verified non-atomic operation
**Severity**: Medium
**Status**: Verified in source

**Evidence** — `src/Mapper.cs:1-3`:
```csharp
if (_isCleared)          // read flag
{{
    Map = Build();
}}
```
""".format(title=TITLE)
OLD_SOURCE = "if (_isCleared)\n{\n    Map = Build();\n}\n"
FIXED_SOURCE = "lock (_sync)\n{\n    if (_isCleared) Map = Build();\n}\n"


@pytest.fixture()
def repo(tmp_path):
    (tmp_path / ".claude" / "knowledge").mkdir(parents=True)
    (tmp_path / ".claude" / "knowledge" / "known-issues.md").write_text(KNOWN_ISSUES, encoding="utf-8")
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "Mapper.cs").write_text(OLD_SOURCE, encoding="utf-8")
    return tmp_path


@pytest.fixture()
def db(tmp_path):
    conn = get_connection(str(tmp_path / "state.db"))
    for fn in (init_schema, init_schema_v2, init_schema_v3, init_schema_v4, init_schema_v5,
               init_schema_v6, init_schema_v7, init_schema_v8, init_schema_v9, init_schema_v10):
        fn(conn)
    return conn


def _cfg(tmp_path):
    return {"dry_run": True, "lock_path": str(tmp_path / "l.lock"), "log_dir": str(tmp_path / "logs"),
            "policies": {"max_daily_impl_tasks": 5, "max_daily_ai_reviews": 1,
                         "max_retries_per_task": 1},
            "impl_runner": {}}


def _bug_task(db, title=TITLE):
    task_id = submit_task(db, "bug_fix", title, approve=True)
    db.execute(
        "INSERT INTO bugs (bug_id, source, classification, severity, title, description, "
        "file_path, evidence, status, task_id, created_at, updated_at) "
        "VALUES ('b1','known_issue','suspected','medium',?,'d',NULL,?, 'approved', ?, 'x','x')",
        (title, json.dumps([]), task_id),
    )
    db.commit()
    return task_id


def _quota_rows(db):
    return db.execute("SELECT COUNT(*) FROM quota_log").fetchone()[0]


def test_open_issue_with_present_evidence_is_not_stale(db, repo):
    assert check_staleness(db, _bug_task(db), str(repo)) is None


def test_stale_when_cited_code_was_changed(db, repo):
    (repo / "src" / "Mapper.cs").write_text(FIXED_SOURCE, encoding="utf-8")
    assert "no longer present" in check_staleness(db, _bug_task(db), str(repo))


def test_stale_when_entry_removed_or_marked_fixed(repo):
    path = repo / ".claude" / "knowledge" / "known-issues.md"
    path.write_text(KNOWN_ISSUES.replace(TITLE, TITLE + " ✅ FIXED"), encoding="utf-8")
    assert parse_known_issues(path.read_text(encoding="utf-8")) == []
    assert known_issue_stale_reason(TITLE, str(repo))


def test_stale_when_advisory_package_is_gone(repo):
    path = repo / ".claude" / "knowledge" / "known-issues.md"
    path.write_text("## Issue 6 — AutoMapper warnings\n**Status**: Observed\n\n"
                    "```\nAutoMapper 14.0.0 — GHSA-aaaa (high)\n```\n", encoding="utf-8")
    proj = repo / "Bench.csproj"
    proj.write_text('<PackageReference Include="AutoMapper" />', encoding="utf-8")
    assert known_issue_stale_reason("AutoMapper warnings", str(repo)) is None
    proj.write_text("<Project />", encoding="utf-8")
    assert "AutoMapper" in known_issue_stale_reason("AutoMapper warnings", str(repo))


def test_pilot_parks_stale_task_without_quota_or_ai_call(db, repo, tmp_path, monkeypatch):
    (repo / "src" / "Mapper.cs").write_text(FIXED_SOURCE, encoding="utf-8")
    monkeypatch.setattr(ip, "REPO_ROOT", str(repo))
    task_id = _bug_task(db)
    adapter = MockClaudeAdapter()
    result = ip.run_impl_pilot(db, _cfg(tmp_path), task_id, adapter=adapter)
    assert result["status"] == "stale"
    assert adapter.calls == [] and _quota_rows(db) == 0
    assert get_task(db, task_id)["status"] == "blocked"


def test_empty_diff_parks_task_and_is_not_retried(db, tmp_path, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    task_id = submit_task(db, "bug_fix", "Some task", approve=True)
    adapter = MockClaudeAdapter(response="```diff\n```")
    cfg = _cfg(tmp_path)
    assert ip.run_impl_pilot(db, cfg, task_id, adapter=adapter)["status"] == "no_change_needed"
    assert get_task(db, task_id)["status"] == "blocked"
    assert ip.run_impl_pilot(db, cfg, task_id, adapter=adapter)["status"] == "blocked"
    assert len(adapter.calls) == 1 and _quota_rows(db) == 1


def test_invalid_responses_stop_at_retry_limit(db, tmp_path, monkeypatch):
    monkeypatch.setattr(ip, "_source_excerpt", lambda *a, **k: "// excerpt")
    task_id = submit_task(db, "bug_fix", "Some task", approve=True)
    adapter = MockClaudeAdapter(response="I cannot do that")
    for _ in range(4):
        ip.run_impl_pilot(db, _cfg(tmp_path), task_id, adapter=adapter)
    assert len(adapter.calls) == 2 and count_attempts(db, task_id) == 2
    assert get_task(db, task_id)["status"] == "exhausted"


def test_excerpt_follows_identifiers_not_fixed_line_numbers(tmp_path, monkeypatch):
    source = tmp_path / "ValueMapper" / "ValueMapperCore" / "ValueMapper.cs"
    source.parent.mkdir(parents=True)
    source.write_text("// filler\n" * 400 + "var x = StaticMapper.GetMap();\n" + "// tail\n" * 100,
                      encoding="utf-8")
    monkeypatch.setattr(ip, "REPO_ROOT", str(tmp_path))
    excerpt = ip._build_source_excerpt({"title": "Race in `StaticMapper.GetMap()`"})
    assert "var x = StaticMapper.GetMap();" in excerpt
    assert len(excerpt) < 2000


def test_model_routing_escalates_only_with_justification():
    from core.model_routing import select_impl_model
    rejected = {"result": "changes_required"}
    high = {"risk_level": "high"}
    assert select_impl_model(high, rejected, {})[0] == "sonnet"
    assert select_impl_model(high, None, {"allow_opus_escalation": True})[0] == "sonnet"
    assert select_impl_model(high, rejected, {"allow_opus_escalation": True})[0] == "opus"


def test_build_env_keeps_nuget_folders_and_drops_secrets(monkeypatch):
    from core.build_runner import build_clean_env
    monkeypatch.setenv("APPDATA", "x")
    monkeypatch.setenv("ProgramFiles", "y")
    monkeypatch.setenv("GH_TOKEN", "secret")
    keys = {k.upper() for k in build_clean_env()}
    assert {"APPDATA", "PROGRAMFILES"} <= keys and "GH_TOKEN" not in keys
