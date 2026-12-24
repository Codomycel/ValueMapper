"""Tests for diff_classifier — deterministic risk classification."""
import pytest
from core.diff_classifier import classify_diff, diff_fingerprint, compute_policy_hash


# ── Helpers ───────────────────────────────────────────────────────────────────

def _diff(filename: str, changed_line: str, action: str = "+") -> str:
    return (
        f"diff --git a/{filename} b/{filename}\n"
        f"index abc123..def456 100644\n"
        f"--- a/{filename}\n"
        f"+++ b/{filename}\n"
        f"@@ -1,1 +1,1 @@\n"
        f"{action}{changed_line}\n"
    )


# ── Empty diff ────────────────────────────────────────────────────────────────

def test_empty_diff_returns_low():
    result = classify_diff("")
    assert result.risk_level == "low"


def test_whitespace_only_diff_returns_low():
    result = classify_diff("   \n  ")
    assert result.risk_level == "low"


# ── Public API ────────────────────────────────────────────────────────────────

def test_public_map_method_is_high_public_api():
    diff = _diff("ValueMapper/ValueMapperCore/ValueMapper.cs",
                 "public static TDst Map<TSrc,TDst>(TSrc source)")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "public_api" in result.categories


def test_public_maplist_method_is_high_public_api():
    diff = _diff("ValueMapper/ValueMapperCore/ValueMapper.cs",
                 "public static List<TDst> MapList<TSrc,TDst>(IEnumerable<TSrc> source)")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "public_api" in result.categories


# ── Cache ─────────────────────────────────────────────────────────────────────

def test_static_mapper_cache_is_high():
    diff = _diff("ValueMapper/ValueMapperCore/StaticMapper.cs",
                 "    private static StaticMapper<TSrc,TDst> _instance;")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "cache" in result.categories


def test_concurrent_dictionary_is_high_cache():
    diff = _diff("ValueMapper/ValueMapperCore/ValueMapper.cs",
                 "    private static ConcurrentDictionary<Type, PropertyInfo[]> _cache = new();")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "cache" in result.categories


# ── Expression compilation ────────────────────────────────────────────────────

def test_expression_lambda_is_high():
    diff = _diff("ValueMapper/ValueMapperCore/StaticMapper.cs",
                 "    var expr = Expression.Lambda<Action<TSrc,TDst>>(body, pSrc, pDst);")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "expression_compilation" in result.categories


def test_compile_call_is_high():
    diff = _diff("ValueMapper/ValueMapperCore/Converter.cs",
                 "    _action = expr.Compile();")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "expression_compilation" in result.categories


# ── Concurrency ───────────────────────────────────────────────────────────────

def test_parallel_for_is_high_concurrency():
    diff = _diff("ValueMapper/ValueMapperCore/ValueMapper.cs",
                 "    Parallel.For(0, items.Count, opts, i => { ... });")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "concurrency" in result.categories


# ── Type conversion — high per correction 1 ──────────────────────────────────

def test_iconvertible_is_high_type_conversion():
    diff = _diff("ValueMapper/ValueMapperCore/Converter.cs",
                 "    if (src is IConvertible c) return (TDst)c.ToType(typeof(TDst), null);")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "type_conversion" in result.categories


def test_convert_changetype_is_high():
    diff = _diff("ValueMapper/ValueMapperCore/Converter.cs",
                 "    return (TDst)Convert.ChangeType(src, typeof(TDst));")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "type_conversion" in result.categories


# ── Dependency / workflow ─────────────────────────────────────────────────────

def test_csproj_change_is_high_dependency():
    diff = _diff("ValueMapper/ValueMapperCore/ValueMapper.csproj",
                 "    <PackageReference Include=\"SomePackage\" Version=\"1.0.0\" />")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "dependency" in result.categories


def test_github_workflow_change_is_high():
    diff = _diff(".github/workflows/build.yml",
                 "    runs-on: ubuntu-latest")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "workflow" in result.categories


# ── Weakened tests — high per correction 1 ───────────────────────────────────

def test_removed_assert_is_high_weakened_tests():
    diff = (
        "diff --git a/ValueMapper/UnitTestXUnitNet6/UnitTests.cs "
        "b/ValueMapper/UnitTestXUnitNet6/UnitTests.cs\n"
        "index abc..def 100644\n"
        "--- a/ValueMapper/UnitTestXUnitNet6/UnitTests.cs\n"
        "+++ b/ValueMapper/UnitTestXUnitNet6/UnitTests.cs\n"
        "@@ -5,1 +5,0 @@\n"
        "-    Assert.Equal(expected, actual);\n"
    )
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "weakened_tests" in result.categories


# ── Test-only change → low ────────────────────────────────────────────────────

def test_test_only_change_is_low():
    diff = _diff("ValueMapper/UnitTestXUnitNet6/UnitTests.cs",
                 "    // added a new test method")
    result = classify_diff(diff)
    assert result.risk_level == "low"
    assert "test_only" in result.categories


# ── Unknown / unrecognized — conservative high per correction 1 ───────────────

def test_unrecognized_file_is_high_unknown():
    diff = _diff("docs/README.md", "Updated some documentation")
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "unknown" in result.categories


# ── Configured high-risk paths ────────────────────────────────────────────────

def test_configured_high_risk_path_is_high():
    cfg = {"risk_classification": {"high_risk_paths": ["custom/critical/"]}}
    diff = _diff("custom/critical/Engine.cs", "some change")
    result = classify_diff(diff, cfg)
    assert result.risk_level == "high"
    assert "configured_high_risk_path" in result.categories


# ── Mixed: high and test files together → high wins ──────────────────────────

def test_mixed_high_and_test_files_gives_high():
    # One test file (no high-risk content) + one source file with cache change
    diff = (
        "diff --git a/ValueMapper/UnitTestXUnitNet6/UnitTests.cs "
        "b/ValueMapper/UnitTestXUnitNet6/UnitTests.cs\n"
        "index a..b 100644\n--- a/f.cs\n+++ b/f.cs\n@@ -1 +1 @@\n+ // new test\n"
        "diff --git a/ValueMapper/ValueMapperCore/ValueMapper.cs "
        "b/ValueMapper/ValueMapperCore/ValueMapper.cs\n"
        "index c..d 100644\n--- a/g.cs\n+++ b/g.cs\n@@ -1 +1 @@\n"
        "+ private static ConcurrentDictionary<Type, object> _cache;\n"
    )
    result = classify_diff(diff)
    assert result.risk_level == "high"
    assert "cache" in result.categories


# ── diff_fingerprint ──────────────────────────────────────────────────────────

def test_fingerprint_stable_across_reruns():
    diff = "diff --git a/f.cs b/f.cs\n+some change"
    fp1 = diff_fingerprint(diff)
    fp2 = diff_fingerprint(diff)
    assert fp1 == fp2


def test_fingerprint_strips_index_sha_lines():
    diff_a = (
        "diff --git a/f.cs b/f.cs\n"
        "index aaaaaa..bbbbbb 100644\n"
        "+some change\n"
    )
    diff_b = (
        "diff --git a/f.cs b/f.cs\n"
        "index cccccc..dddddd 100644\n"
        "+some change\n"
    )
    assert diff_fingerprint(diff_a) == diff_fingerprint(diff_b)


def test_fingerprint_different_for_different_diffs():
    fp1 = diff_fingerprint("diff --git a/f.cs b/f.cs\n+change A")
    fp2 = diff_fingerprint("diff --git a/f.cs b/f.cs\n+change B")
    assert fp1 != fp2


def test_fingerprint_different_for_different_task_ids():
    diff = "diff --git a/f.cs b/f.cs\n+some change"
    fp1 = diff_fingerprint(diff, task_id="task-1")
    fp2 = diff_fingerprint(diff, task_id="task-2")
    assert fp1 != fp2


def test_fingerprint_different_for_different_policy():
    diff = "diff --git a/f.cs b/f.cs\n+some change"
    fp1 = diff_fingerprint(diff, policy_hash="abc")
    fp2 = diff_fingerprint(diff, policy_hash="xyz")
    assert fp1 != fp2


def test_fingerprint_is_16_hex_chars():
    fp = diff_fingerprint("diff --git a/f.cs b/f.cs\n+change")
    assert len(fp) == 16
    assert all(c in "0123456789abcdef" for c in fp)


# ── compute_policy_hash ───────────────────────────────────────────────────────

def test_policy_hash_stable_same_config():
    cfg = {"code_reviewer": {"model": "claude-sonnet", "max_turns": 5}}
    h1 = compute_policy_hash(cfg)
    h2 = compute_policy_hash(cfg)
    assert h1 == h2
    assert len(h1) == 8


def test_policy_hash_changes_with_model():
    cfg1 = {"code_reviewer": {"model": "claude-sonnet", "max_turns": 5}}
    cfg2 = {"code_reviewer": {"model": "claude-opus", "max_turns": 5}}
    assert compute_policy_hash(cfg1) != compute_policy_hash(cfg2)
