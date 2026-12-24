"""Tests for diagnostic_parser — text-only, no subprocess."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core.diagnostic_parser import (
    fingerprint_finding,
    parse_build_output,
    parse_github_bug_reports,
    parse_known_issues,
    parse_test_output,
)


# ── Build output ──────────────────────────────────────────────────────────────

def test_build_error_parsed():
    text = "ValueMapper.cs(122,5): error CS8625: Cannot convert null literal to non-nullable reference type."
    findings = parse_build_output(text)
    assert len(findings) == 1
    f = findings[0]
    assert f.source == "build"
    assert f.classification == "confirmed"
    assert f.severity == "high"
    assert "CS8625" in f.title
    assert f.file_path is not None
    assert len(f.evidence) > 0


def test_nullable_warning_is_code_quality():
    text = "ValueMapper.cs(234,17): warning CS8600: Converting null literal to non-nullable reference type."
    findings = parse_build_output(text)
    assert len(findings) == 1
    f = findings[0]
    assert f.source == "warning"
    assert f.classification == "code_quality"
    assert f.severity == "low"


def test_nu1903_vulnerability_classified_security():
    text = "warning NU1903 Package 'AutoMapper 14.0.0' has a known high severity vulnerability, GHSA-6vhm-j9h7-f9gh"
    findings = parse_build_output(text)
    assert len(findings) == 1
    f = findings[0]
    assert f.source == "vulnerability"
    assert f.classification == "security"
    assert f.severity == "medium"
    assert "GHSA-6vhm-j9h7-f9gh" in f.title


def test_no_errors_returns_empty():
    text = "Build succeeded.\n0 Errors(s), 0 Warning(s)"
    findings = parse_build_output(text)
    assert findings == []


def test_multiple_errors_in_one_output():
    text = (
        "ValueMapper.cs(122,5): error CS8625: msg1\n"
        "ValueMapper.cs(234,17): warning CS8600: msg2\n"
        "ValueMapper.cs(144,5): error CS8625: msg3\n"
    )
    findings = parse_build_output(text)
    errors = [f for f in findings if f.source == "build"]
    warnings = [f for f in findings if f.source == "warning"]
    assert len(errors) == 2
    assert len(warnings) == 1


# ── Test output ───────────────────────────────────────────────────────────────

def test_xunit_failure_parsed():
    text = "  ✗ ValueMapperTests.MapSimpleObject\n    Assert.Equal() failure\n    Expected: 42"
    findings = parse_test_output(text)
    assert len(findings) >= 1
    f = findings[0]
    assert f.source == "test"
    assert f.classification == "confirmed"
    assert f.severity == "high"
    assert "MapSimpleObject" in f.title


def test_failed_count_fallback():
    text = "Failed: 3, Passed: 22, Total: 25"
    findings = parse_test_output(text)
    assert len(findings) == 1
    assert findings[0].source == "test"


def test_all_tests_pass_returns_empty():
    text = "Passed: 25, Failed: 0, Total: 25"
    findings = parse_test_output(text)
    assert findings == []


# ── Known issues ──────────────────────────────────────────────────────────────

def test_known_issue_confirmed_defect_parsed():
    text = """
## Issue 1 — CI silently swallows test failures ✅ FIXED

**Classification**: Confirmed defect → **Resolved**
**Severity**: High
**Status**: Fixed in .github/workflows/build.yml

## Issue 2 — Non-atomic cache invalidation

**Classification**: Verified non-atomic operation
**Severity**: Medium
**Status**: Verified in source; not yet fixed
"""
    findings = parse_known_issues(text)
    # Issue 1 is fixed — should be skipped
    assert all("CI silently" not in f.title for f in findings)
    # Issue 2 is open — should appear
    assert any("Non-atomic" in f.title for f in findings)


def test_known_issue_design_limitation_classified():
    text = """
## Issue 4 — Dictionary properties are reference-copied

**Classification**: Design limitation (documented behaviour)
**Severity**: Low
**Status**: Confirmed by test assertions
"""
    findings = parse_known_issues(text)
    assert len(findings) == 1
    assert findings[0].classification == "design_limitation"


def test_fingerprint_stable_across_calls():
    fp1 = fingerprint_finding("build", "CS8625 error in ValueMapper.cs", "Cannot convert null")
    fp2 = fingerprint_finding("build", "CS8625 error in ValueMapper.cs", "Cannot convert null")
    assert fp1 == fp2
    assert len(fp1) == 16


def test_fingerprint_differs_for_different_sources():
    fp_build = fingerprint_finding("build", "same title", "same desc")
    fp_test = fingerprint_finding("test", "same title", "same desc")
    assert fp_build != fp_test


# ── GitHub reports ────────────────────────────────────────────────────────────

class _Issue:
    def __init__(self, title, body=""):
        self.title = title
        self.body = body


def test_github_bug_report_classified_suspected():
    issues = [_Issue("NullRef in MapList", "Steps: ...")]
    findings = parse_github_bug_reports(issues)
    assert len(findings) == 1
    f = findings[0]
    assert f.source == "github"
    assert f.classification == "suspected"
    assert f.severity == "low"
    assert f.title == "NullRef in MapList"
