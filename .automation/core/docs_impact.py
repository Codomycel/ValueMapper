"""Which documentation a merged diff may have made outdated. No AI, no writes.

Documentation files never trigger anything, so a docs-only change cannot cause
another docs update.
"""

_RULES = (
    ("ValueMapper/ValueMapperCore/", ("README.md", "CLAUDE.md", ".claude/knowledge/architecture.md",
                                      ".claude/knowledge/module-map.md",
                                      ".claude/knowledge/known-issues.md")),
    ("ValueMapper/UnitTestXUnitNet6/", (".claude/knowledge/module-map.md",)),
    ("ValueMapper/Benchmark/", (".claude/knowledge/module-map.md",
                                ".claude/knowledge/known-issues.md")),
    (".automation/", (".automation/README.md",)),
    (".github/workflows/", (".automation/README.md",)),
)


def affected_docs(changed_paths: list) -> list:
    docs: list = []
    for path in (p.strip().replace("\\", "/") for p in changed_paths):
        if not path or path.endswith(".md") or path.startswith((".claude/", ".automation/tests/")):
            continue
        for prefix, targets in _RULES:
            if path.startswith(prefix):
                docs.extend(t for t in targets if t not in docs)
    return docs
