"""Assembles project context for the feature suggestion prompt."""
import os
import subprocess
from dataclasses import dataclass, field

# Patchable in tests
_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


@dataclass
class ProjectContext:
    sections: list
    total_chars: int
    is_meaningful: bool
    head_commit: str = ""


def build_context(cfg: dict, last_scan_commit: str = None) -> ProjectContext:
    fs_cfg = cfg.get("feature_suggester", {})
    max_chars = fs_cfg.get("max_context_chars", 8000)
    lookback_days = fs_cfg.get("git_lookback_days", 30)
    excluded_prefixes = fs_cfg.get("excluded_path_prefixes", [])
    excluded_exts = fs_cfg.get("excluded_extensions", [])

    head_commit = _git_cmd(["git", "rev-parse", "--short", "HEAD"]).strip()

    sections = []

    claude_md = _read_file(os.path.join(_REPO_ROOT, "CLAUDE.md"))
    sections.append(("## Project Guide (CLAUDE.md)", claude_md))

    known_issues = _read_file(
        os.path.join(_REPO_ROOT, ".claude", "knowledge", "known-issues.md")
    )
    sections.append(("## Known Issues", known_issues))

    if last_scan_commit:
        git_log = _git_cmd(["git", "log", "--oneline", f"{last_scan_commit}..HEAD"])
    else:
        git_log = _git_cmd(
            ["git", "log", "--oneline", f"--since={lookback_days} days ago"]
        )
    sections.append(("## Recent Git Activity", git_log.strip() or "(no recent changes)"))

    if last_scan_commit:
        git_stat = _git_cmd(["git", "diff", "--stat", f"{last_scan_commit}..HEAD"])
    else:
        git_stat = _git_cmd(["git", "diff", "--stat", "HEAD~5..HEAD"])
    git_stat = _filter_paths(git_stat, excluded_prefixes, excluded_exts)
    sections.append(("## Changed Files", git_stat.strip() or "(no file changes)"))

    module_map = _read_file(
        os.path.join(_REPO_ROOT, ".claude", "knowledge", "module-map.md")
    )
    sections.append(("## Module Map", module_map))

    is_meaningful = bool(
        git_log.strip() and git_log.strip() != "(no recent changes)"
    )

    assembled, total = _assemble_under_budget(sections, max_chars)
    return ProjectContext(
        sections=assembled,
        total_chars=total,
        is_meaningful=is_meaningful,
        head_commit=head_commit,
    )


def render_context(ctx: ProjectContext) -> str:
    parts = []
    for header, content in ctx.sections:
        parts.append(f"{header}\n\n{content}")
    return "\n\n---\n\n".join(parts)


def _read_file(path: str) -> str:
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except FileNotFoundError:
        return "(file not found)"


def _git_cmd(args: list) -> str:
    try:
        result = subprocess.run(
            args,
            capture_output=True,
            text=True,
            cwd=_REPO_ROOT,
            timeout=30,
        )
        return result.stdout
    except Exception:
        return ""


def _filter_paths(text: str, excluded_prefixes: list, excluded_exts: list) -> str:
    lines = []
    for line in text.splitlines():
        if any(p in line for p in excluded_prefixes):
            continue
        if any(line.rstrip().endswith(e) for e in excluded_exts):
            continue
        lines.append(line)
    return "\n".join(lines)


def _assemble_under_budget(sections: list, max_chars: int) -> tuple:
    result = []
    total = 0
    for header, content in sections:
        entry_len = len(header) + 2 + len(content)
        if total + entry_len <= max_chars:
            result.append((header, content))
            total += entry_len
        else:
            remaining = max_chars - total
            available = remaining - len(header) - 7
            if available > 20:
                clipped = content[:available] + "..."
                result.append((header, clipped))
                total += len(header) + 2 + len(clipped)
            break
    return result, total
