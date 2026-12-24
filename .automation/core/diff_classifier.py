"""Deterministic risk classification of git diffs. No AI, no subprocess.

Risk levels:
  high   — changes requiring AI review (correction 1: type conversion and unknown
            changes are high, not medium)
  medium — not currently used for gating; reserved for future tiered policies
  low    — test-only changes with no high-risk content; review is skipped

Conservative rule: when changed files do not match any configured high-risk path
and no recognized category fires, the diff is classified high (unknown = high).

Correction 1 compliance:
- Existing cfg["risk_classification"]["high_risk_paths"] are respected.
- type_conversion is high risk (not medium).
- Diffs that weaken or remove tests (remove Assert.*) are high risk.
- Unknown/unrecognized changes are high risk.
"""
import hashlib
import re
from dataclasses import dataclass, field


# ── Patterns applied to changed lines (+/-) and file paths ──────────────────

# High-risk patterns in changed lines
_HIGH_LINE_PATTERNS: list[tuple[str, str]] = [
    # Public API surface of ValueMapper
    (r"\bpublic\b.*\bMap\b",            "public_api"),
    (r"\bpublic\b.*\bMapList\b",        "public_api"),
    (r"\bpublic\b.*\bPreWarm\b",        "public_api"),
    (r"\bpublic\b.*\bClear\b",          "public_api"),
    (r"\bpublic\b.*\binterface\b",      "public_api"),
    (r"\[ValueMapper",                   "public_api"),   # attributes

    # Compiled mapping cache
    (r"StaticMapper<",                  "cache"),
    (r"Converter<",                     "cache"),
    (r"ConcurrentDictionary",           "cache"),
    (r"_cache\b",                        "cache"),
    (r"_compiled\b",                     "cache"),

    # Expression compilation
    (r"Expression\.",                   "expression_compilation"),
    (r"\.Compile\(\)",                  "expression_compilation"),
    (r"LambdaExpression",              "expression_compilation"),
    (r"Expression\.Lambda",            "expression_compilation"),

    # Concurrency and thread safety
    (r"Parallel\.For\b",               "concurrency"),
    (r"\block\b",                       "concurrency"),
    (r"Interlocked\.",                  "concurrency"),
    (r"\bvolatile\b",                   "concurrency"),
    (r"Monitor\.",                      "concurrency"),
    (r"Mutex\b",                        "concurrency"),
    (r"SemaphoreSlim\b",               "concurrency"),

    # Type conversion — classified high per correction 1
    (r"IConvertible",                   "type_conversion"),
    (r"\bConvert\.",                    "type_conversion"),
    (r"TypeConverter",                  "type_conversion"),
    (r"ChangeType\(",                   "type_conversion"),
]

# High-risk patterns matched against file paths in the diff
_HIGH_PATH_PATTERNS: list[tuple[str, str]] = [
    (r"\.csproj$",                      "dependency"),
    (r"\.github/workflows/",            "workflow"),
    (r"Directory\.Build\.",             "msbuild"),
    (r"NuGet\.Config",                  "msbuild"),
    (r"global\.json",                   "msbuild"),
]

# Test-weakening patterns (removed Assert lines)
_WEAKENED_TEST_RE = re.compile(r"^-.*Assert\.", re.MULTILINE)

# File path prefix for test files
_TEST_PATH_PREFIX = "ValueMapper/UnitTestXUnitNet6/"


@dataclass
class ClassifiedDiff:
    risk_level: str                # 'low'|'high'
    categories: list[str] = field(default_factory=list)
    affected_files: list[str] = field(default_factory=list)
    reason: str = ""


def classify_diff(diff_text: str, cfg: dict | None = None) -> ClassifiedDiff:
    """
    Classify a git diff deterministically.

    Uses cfg["risk_classification"]["high_risk_paths"] in addition to built-in rules.
    Unknown changes (non-empty diff, no test-only classification) → high risk.
    """
    cfg = cfg or {}
    configured_high_paths: list[str] = (
        cfg.get("risk_classification", {}).get("high_risk_paths", [])
    )

    if not diff_text or not diff_text.strip():
        return ClassifiedDiff(risk_level="low", reason="empty diff")

    affected_files = _extract_affected_files(diff_text)
    categories: list[str] = []

    # ── Check configured high-risk paths ────────────────────────────────────
    for f in affected_files:
        for hrp in configured_high_paths:
            norm_hrp = hrp.rstrip("/")
            if f.startswith(norm_hrp + "/") or f.startswith(norm_hrp):
                _add_cat(categories, "configured_high_risk_path")

    # ── Check built-in high-risk path patterns ────────────────────────────
    for f in affected_files:
        for pattern, cat in _HIGH_PATH_PATTERNS:
            if re.search(pattern, f):
                _add_cat(categories, cat)

    # ── Scan changed lines ────────────────────────────────────────────────
    changed_lines = [
        line for line in diff_text.splitlines()
        if line.startswith("+") or line.startswith("-")
    ]
    for line in changed_lines:
        for pattern, cat in _HIGH_LINE_PATTERNS:
            if re.search(pattern, line):
                _add_cat(categories, cat)

    # ── Weakened or removed tests ─────────────────────────────────────────
    if _WEAKENED_TEST_RE.search(diff_text):
        _add_cat(categories, "weakened_tests")

    # ── Determine risk level ──────────────────────────────────────────────
    if categories:
        return ClassifiedDiff(
            risk_level="high",
            categories=categories,
            affected_files=affected_files,
            reason=f"high-risk categories detected: {', '.join(categories)}",
        )

    # Test-only check: all changed files are under the test directory
    if affected_files and all(f.startswith(_TEST_PATH_PREFIX) for f in affected_files):
        return ClassifiedDiff(
            risk_level="low",
            categories=["test_only"],
            affected_files=affected_files,
            reason="all changes are test-only with no high-risk content",
        )

    # Conservative: non-empty, non-test-only, unrecognized → high (correction 1)
    return ClassifiedDiff(
        risk_level="high",
        categories=["unknown"],
        affected_files=affected_files,
        reason="unrecognized change pattern — classifying conservatively as high risk",
    )


def diff_fingerprint(diff_text: str, task_id: str = "",
                     base_commit: str = "", policy_hash: str = "") -> str:
    """
    Stable 16-hex-char SHA-256 fingerprint of the diff bound to task and policy.

    Strips unstable index-SHA lines before hashing so the fingerprint is
    reproducible for the same logical change regardless of re-run timing.
    """
    normalized = _normalize_diff(diff_text)
    key = "|".join([normalized, task_id or "", base_commit or "", policy_hash or ""])
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def compute_policy_hash(cfg: dict) -> str:
    """Short hash representing the review policy (model + max_turns)."""
    cr = cfg.get("code_reviewer", {})
    model = cr.get("model", "claude-sonnet")
    max_turns = str(cr.get("max_turns", 5))
    key = f"{model}:{max_turns}"
    return hashlib.sha256(key.encode()).hexdigest()[:8]


# ── Internal helpers ──────────────────────────────────────────────────────────

def _normalize_diff(diff_text: str) -> str:
    """Remove lines with unstable content (index SHAs) for a stable fingerprint."""
    lines = []
    for line in diff_text.splitlines():
        if line.startswith("index "):
            continue
        if line.startswith("Binary files"):
            continue
        lines.append(line)
    return "\n".join(lines)


def _extract_affected_files(diff_text: str) -> list[str]:
    """Parse file paths from 'diff --git a/... b/...' header lines."""
    files = []
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            parts = line.split(" ")
            if len(parts) >= 4:
                b_path = parts[-1]
                if b_path.startswith("b/"):
                    b_path = b_path[2:]
                if b_path not in files:
                    files.append(b_path)
    return files


def _add_cat(categories: list[str], cat: str) -> None:
    if cat not in categories:
        categories.append(cat)
