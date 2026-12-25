"""Assembles project context for the feature suggestion prompt."""
import os
import subprocess
from dataclasses import dataclass, field

from core.runtime_paths import REPO_ROOT as _REPO_ROOT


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

    # C# excerpts first so they always get budget — small, high-signal for known issues
    cs_excerpts = _read_cs_excerpts()
    if cs_excerpts:
        sections.append(("## C# Source Excerpts (open issues)", cs_excerpts))

    # Known Issues after excerpts; truncated by budget if necessary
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

    if last_scan_commit:
        git_stat = _git_cmd(["git", "diff", "--stat", f"{last_scan_commit}..HEAD"])
    else:
        git_stat = _git_cmd(["git", "diff", "--stat", "HEAD~5..HEAD"])
    git_stat = _filter_paths(git_stat, excluded_prefixes, excluded_exts)
    sections.append(("## Changed Files", git_stat.strip() or "(no file changes)"))
    sections.append(("## Recent Git Activity", git_log.strip() or "(no recent changes)"))

    # Module Map last — lowest budget priority; High-Risk table is most valuable part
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


def _read_cs_excerpts() -> str:
    """Key ValueMapper.cs lines for open known issues (Issues 2 and 7).

    Issue 2 — non-atomic StaticMapper.GetMap() volatile flag (lines 41-51).
    Issue 7 — CS8625/CS8600 nullable annotations at public signatures and PropertyInfo local.
    """
    cs_path = os.path.join(
        _REPO_ROOT, "ValueMapper", "ValueMapperCore", "ValueMapper.cs"
    )
    try:
        with open(cs_path, encoding="utf-8") as f:
            raw_lines = f.readlines()
    except FileNotFoundError:
        return "(file not found)"

    total = len(raw_lines)
    excerpts = []

    def _snip(start0: int, end0: int, label: str) -> None:
        if end0 <= total:
            body = "".join(raw_lines[start0:end0]).rstrip()
            excerpts.append(f"// {label}\n{body}")

    _snip(40, 51, "ValueMapper.cs:41-51 — StaticMapper.GetMap() non-atomic flag (Issue 2)")
    _snip(121, 122, "ValueMapper.cs:122 — Map signature (Issue 7 CS8625)")
    _snip(143, 144, "ValueMapper.cs:144 — MapList signature (Issue 7 CS8625)")
    _snip(233, 242, "ValueMapper.cs:234-242 — PropertyInfo nullable locals (Issue 7 CS8600)")

    return "\n\n".join(excerpts)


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
