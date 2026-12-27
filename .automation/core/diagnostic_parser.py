"""Normalise dotnet build/test output and known-issues.md into RawFinding objects.

Text-only module — no subprocess calls, fully testable with string inputs.

Classification rules (correction 8: warnings are not confirmed defects):
  'build' + error CS*         → confirmed, high
  'warning' + CS86xx          → code_quality, low
  'vulnerability' + NU1903    → security, medium
  'test' + xUnit failure      → confirmed, high
  'known_issue' Confirmed     → confirmed (varies)
  'known_issue' Design limit  → design_limitation
  'known_issue' Non-atomic    → suspected
  'github' bug label          → suspected, low
"""
import hashlib
import json
import re
from dataclasses import dataclass, field


@dataclass
class RawFinding:
    source: str             # 'build'|'test'|'warning'|'vulnerability'|'known_issue'|'github'
    classification: str     # 'confirmed'|'code_quality'|'security'|'suspected'|'design_limitation'
    severity: str           # 'high'|'medium'|'low'
    title: str
    description: str
    file_path: str | None
    evidence: list[str] = field(default_factory=list)


# ── MSBuild patterns ──────────────────────────────────────────────────────────

_BUILD_ERROR_RE = re.compile(
    r"(?P<file>[^(]+)\((?P<line>\d+),\d+\):\s+error\s+(?P<code>CS\d+):\s+(?P<msg>.+)"
)
_BUILD_WARN_NULLABLE_RE = re.compile(
    r"(?P<file>[^(]+)\((?P<line>\d+),\d+\):\s+warning\s+(?P<code>CS86\d\d):\s+(?P<msg>.+)"
)
_VULN_WARN_RE = re.compile(
    r"warning\s+(?P<code>NU1903).+?(?P<ghsa>GHSA-[\w-]+)"
)
_VULN_PKG_RE = re.compile(r"Package\s+'?(?P<pkg>[^']+?)'?\s+(?:\d[\d.]+)?", re.IGNORECASE)

# ── xUnit patterns ────────────────────────────────────────────────────────────

_XUNIT_FAIL_RE = re.compile(r"^\s+(?:✗|X|Failed)\s+(?P<name>\S+.*)")
_XUNIT_FAIL_COUNT_RE = re.compile(r"Failed:\s*(\d+)")

# ── known-issues.md patterns ──────────────────────────────────────────────────

_KI_HEADING_RE = re.compile(r"^##\s+Issue\s+\d+\s+[—–-]+\s+(?P<title>.+?)(?:\s*✅.*)?$", re.MULTILINE)
_KI_CLASSIF_RE = re.compile(
    r"\*\*Classification\*\*:\s*(?P<text>[^\n]+)", re.IGNORECASE
)
_KI_SEVERITY_RE = re.compile(r"\*\*Severity\*\*:\s*(?P<text>[^\n]+)", re.IGNORECASE)
_KI_STATUS_RE = re.compile(r"\*\*Status\*\*:\s*(?P<text>[^\n]+)", re.IGNORECASE)


def fingerprint_finding(source: str, title: str, description: str) -> str:
    key = source + ":" + _normalize(title) + ":" + _normalize(description)
    return hashlib.sha256(key.encode()).hexdigest()[:16]


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w\s]", " ", text.lower())).strip()


# ── Public parse functions ────────────────────────────────────────────────────

def parse_build_output(text: str) -> list[RawFinding]:
    """Parse MSBuild stderr/stdout for errors and nullable/vulnerability warnings."""
    findings: list[RawFinding] = []
    for line in text.splitlines():
        m = _BUILD_ERROR_RE.search(line)
        if m:
            fp = m.group("file").strip()
            msg = m.group("msg").strip()
            title = f"Build error {m.group('code')} in {_basename(fp)}"
            findings.append(RawFinding(
                source="build",
                classification="confirmed",
                severity="high",
                title=title,
                description=msg,
                file_path=fp,
                evidence=[line.strip()],
            ))
            continue

        m = _BUILD_WARN_NULLABLE_RE.search(line)
        if m:
            fp = m.group("file").strip()
            msg = m.group("msg").strip()
            code = m.group("code")
            title = f"Nullable warning {code} in {_basename(fp)}"
            findings.append(RawFinding(
                source="warning",
                classification="code_quality",
                severity="low",
                title=title,
                description=msg,
                file_path=fp,
                evidence=[line.strip()],
            ))
            continue

        m = _VULN_WARN_RE.search(line)
        if m:
            ghsa = m.group("ghsa")
            pkg_m = _VULN_PKG_RE.search(line)
            pkg = pkg_m.group("pkg").strip() if pkg_m else "unknown package"
            title = f"Vulnerability {ghsa} in {pkg}"
            findings.append(RawFinding(
                source="vulnerability",
                classification="security",
                severity="medium",
                title=title,
                description=f"Package {pkg} has known vulnerability {ghsa}",
                file_path=None,
                evidence=[line.strip()],
            ))

    return findings


def parse_test_output(text: str) -> list[RawFinding]:
    """Parse xUnit test runner output for failed tests."""
    findings: list[RawFinding] = []
    lines = text.splitlines()

    for i, line in enumerate(lines):
        m = _XUNIT_FAIL_RE.match(line)
        if m:
            name = m.group("name").strip()
            # Gather a few lines of context as evidence
            evidence = [l.strip() for l in lines[i:i + 5] if l.strip()]
            findings.append(RawFinding(
                source="test",
                classification="confirmed",
                severity="high",
                title=f"Test failure: {name}",
                description=f"xUnit test '{name}' failed",
                file_path=None,
                evidence=evidence,
            ))

    # Fallback: "Failed: N" summary with no individual test names
    if not findings:
        m = _XUNIT_FAIL_COUNT_RE.search(text)
        if m and int(m.group(1)) > 0:
            findings.append(RawFinding(
                source="test",
                classification="confirmed",
                severity="high",
                title=f"Test suite failure ({m.group(1)} failed)",
                description="One or more xUnit tests failed",
                file_path=None,
                evidence=[l.strip() for l in lines if "Failed" in l or "Error" in l][:5],
            ))

    return findings


def parse_known_issues(text: str) -> list[RawFinding]:
    """Extract open (non-fixed) issues from known-issues.md."""
    findings: list[RawFinding] = []
    # Split into sections by ## heading
    sections = re.split(r"(?=^##\s+Issue)", text, flags=re.MULTILINE)

    for section in sections:
        heading_m = _KI_HEADING_RE.match(section.strip())
        if not heading_m:
            continue
        title = heading_m.group("title").strip()

        classif_m = _KI_CLASSIF_RE.search(section)
        raw_classif = classif_m.group("text").strip() if classif_m else ""

        status_m = _KI_STATUS_RE.search(section)
        status_text = status_m.group("text").strip() if status_m else ""
        # Skip issues that are resolved/fixed (but not "not yet fixed")
        status_lower = status_text.lower()
        is_resolved = "resolved" in raw_classif.lower() or bool(
            re.search(r"✅|\b(FIXED|RESOLVED)\b", section.strip().split("\n", 1)[0])
        ) or status_lower.lstrip("*✅ ").startswith(("fixed", "resolved")) or (
            "fixed" in status_lower and "not" not in status_lower and "yet" not in status_lower
        )
        if is_resolved:
            continue

        severity_m = _KI_SEVERITY_RE.search(section)
        severity_text = severity_m.group("text").strip().lower() if severity_m else "low"
        severity = "high" if "high" in severity_text else "medium" if "medium" in severity_text else "low"

        classification = _map_ki_classification(raw_classif.lower())

        # First paragraph after heading as description
        paras = [p.strip() for p in re.split(r"\n{2,}", section) if p.strip()]
        description = paras[1] if len(paras) > 1 else title

        findings.append(RawFinding(
            source="known_issue",
            classification=classification,
            severity=severity,
            title=title,
            description=description[:500],
            file_path=None,
            evidence=[l.strip() for l in section.splitlines() if l.strip()][:8],
        ))

    return findings


def parse_github_bug_reports(issues: list) -> list[RawFinding]:
    """Convert GitHub issue objects (title, body attributes) to RawFindings."""
    findings = []
    for issue in issues:
        title = getattr(issue, "title", "") or ""
        body = getattr(issue, "body", "") or ""
        findings.append(RawFinding(
            source="github",
            classification="suspected",
            severity="low",
            title=title.strip(),
            description=(body[:300].strip() if body else title),
            file_path=None,
            evidence=[title],
        ))
    return findings


# ── Helpers ───────────────────────────────────────────────────────────────────

def _basename(path: str) -> str:
    return path.strip().rsplit("/", 1)[-1].rsplit("\\", 1)[-1]


def _map_ki_classification(text: str) -> str:
    if "confirmed defect" in text:
        return "confirmed"
    if "design limitation" in text:
        return "design_limitation"
    if "non-atomic" in text or "concurrency" in text or "suspected" in text:
        return "suspected"
    if "security" in text or "vulnerability" in text:
        return "security"
    return "suspected"
