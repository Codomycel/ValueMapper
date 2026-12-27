"""Deterministic "is this task still worth an AI call?" checks.

Runs before any quota is reserved. Every check fails open (returns None) when the
evidence needed to prove staleness is missing, so only provable cases are parked.
"""
import glob
import os
import re
import subprocess

from .diagnostic_parser import parse_known_issues

KNOWN_ISSUES_PATH = ".claude/knowledge/known-issues.md"

_EVIDENCE_PATH_RE = re.compile(r"\*\*Evidence\*\*[^`\n]*`(?P<path>[^`:]+\.\w+)(?::[\d\-]+)?`")
_CSHARP_BLOCK_RE = re.compile(r"```csharp\s*\n(.*?)```", re.DOTALL)
_ADVISORY_RE = re.compile(r"^(?P<pkg>[\w.]+)\s+\d[\w.\-]*\s+\S+\s+GHSA-", re.MULTILINE)


def _read(path: str) -> str | None:
    try:
        with open(path, encoding="utf-8-sig") as f:
            return f.read()
    except OSError:
        return None


def _squash(text: str) -> str:
    """Drop comments and all whitespace so formatting changes do not matter."""
    return re.sub(r"\s+", "", re.sub(r"//[^\n]*", "", text))


def known_issue_stale_reason(title: str, repo_root: str,
                             known_issues_path: str = KNOWN_ISSUES_PATH) -> str | None:
    """Reason when a known-issues.md entry is closed or its cited evidence is gone."""
    text = _read(os.path.join(repo_root, known_issues_path))
    if text is None:
        return None

    if title not in {f.title for f in parse_known_issues(text)}:
        return "no open entry with this title in known-issues.md"

    section = next(
        (s for s in re.split(r"(?=^##\s)", text, flags=re.MULTILINE) if title in s.split("\n", 1)[0]),
        "",
    )

    path_m = _EVIDENCE_PATH_RE.search(section)
    block_m = _CSHARP_BLOCK_RE.search(section)
    if path_m and block_m:
        source = _read(os.path.join(repo_root, path_m.group("path")))
        snippet = _squash(block_m.group(1))
        if source is not None and snippet and snippet not in _squash(source):
            return f"cited evidence code is no longer present in {path_m.group('path')}"

    packages = set(_ADVISORY_RE.findall(section))
    if packages:
        projects = glob.glob(os.path.join(repo_root, "**", "*.csproj"), recursive=True)
        contents = [_read(p) or "" for p in projects]
        if projects and not any(f'Include="{pkg}"' in c for pkg in packages for c in contents):
            return f"package(s) no longer referenced: {', '.join(sorted(packages))}"

    return None


def _closing_commit(repo_root: str, issue_number: int) -> str | None:
    """Short SHA of a commit on HEAD that declares it closes the issue."""
    pattern = rf"(close[sd]?|fix(e[sd])?|resolve[sd]?) #{int(issue_number)}([^0-9]|$)"
    try:
        r = subprocess.run(
            ["git", "log", "-1", "-i", "-E", f"--grep={pattern}", "--format=%h"],
            cwd=repo_root, capture_output=True, text=True, timeout=30,
        )
    except (OSError, subprocess.TimeoutExpired):
        return None
    return (r.stdout.strip() or None) if r.returncode == 0 else None


def check_staleness(conn, task_id: str, repo_root: str) -> str | None:
    """Return why a task needs no implementation, or None if it may proceed."""
    bug = conn.execute(
        "SELECT bug_id, source, title FROM bugs WHERE task_id=?", (task_id,)
    ).fetchone()

    admission = conn.execute(
        "SELECT source_type, source_id FROM task_admission_records "
        "WHERE task_id=? AND decision='admitted'", (task_id,)
    ).fetchone()
    if admission:
        issue = conn.execute(
            "SELECT issue_number FROM github_issue_records "
            "WHERE source_type=? AND source_id=? AND status='published' "
            "AND issue_number IS NOT NULL",
            (admission["source_type"], admission["source_id"]),
        ).fetchone()
        if issue:
            sha = _closing_commit(repo_root, issue["issue_number"])
            if sha:
                return f"issue #{issue['issue_number']} already closed by commit {sha}"
        if bug is None and admission["source_type"] == "bug":
            bug = conn.execute(
                "SELECT bug_id, source, title FROM bugs WHERE bug_id=?",
                (admission["source_id"],),
            ).fetchone()

    if bug and bug["source"] == "known_issue":
        return known_issue_stale_reason(bug["title"], repo_root)
    return None
