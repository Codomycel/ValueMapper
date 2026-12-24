"""GitHub adapter restricted to Codomycel/ValueMapper and permitted operations."""
import json
import re
import shutil
import subprocess
from dataclasses import dataclass

_ALLOWED_REPO = "Codomycel/ValueMapper"
_ALLOWED_LABEL = "ai-suggested"


class GithubAdapterError(Exception):
    pass


@dataclass
class GithubIssue:
    number: int
    title: str
    state: str


class GhCliAdapter:
    """Real adapter. Hardcoded to Codomycel/ValueMapper; never exposes credentials."""

    _REPO = _ALLOWED_REPO

    def _gh(self, *args: str) -> str:
        if not shutil.which("gh"):
            raise GithubAdapterError("gh CLI not found on PATH")
        proc = subprocess.run(
            ["gh", *args, "--repo", self._REPO],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            raise GithubAdapterError(f"gh error: {proc.stderr.strip()}")
        return proc.stdout

    def list_issues(self, label: str = _ALLOWED_LABEL) -> list:
        if label != _ALLOWED_LABEL:
            raise GithubAdapterError(f"Label '{label}' is not permitted")
        raw = self._gh(
            "issue", "list",
            "--label", label,
            "--json", "number,title,state",
            "--limit", "200",
        )
        items = json.loads(raw or "[]")
        return [GithubIssue(number=i["number"], title=i["title"], state=i["state"]) for i in items]

    def issue_exists(self, title: str) -> bool:
        issues = self.list_issues()
        norm = _norm(title)
        return any(_norm(i.title) == norm for i in issues)

    def find_issue(self, title: str) -> "GithubIssue | None":
        """Return the first issue whose normalized title matches, or None."""
        norm = _norm(title)
        for issue in self.list_issues():
            if _norm(issue.title) == norm:
                return issue
        return None

    def create_issue(self, title: str, body: str) -> GithubIssue:
        if self.issue_exists(title):
            raise GithubAdapterError(f"An issue with a matching title already exists: {title!r}")
        raw = self._gh(
            "issue", "create",
            "--title", title,
            "--body", body,
            "--label", _ALLOWED_LABEL,
            "--json", "number,title,state",
        )
        data = json.loads(raw)
        return GithubIssue(number=data["number"], title=data["title"], state=data["state"])


class MockGithubAdapter:
    """Injectable mock for tests — never calls gh CLI."""

    def __init__(self, existing_issues: list = None):
        self._issues = list(existing_issues or [])
        self.created = []

    def list_issues(self, label: str = _ALLOWED_LABEL) -> list:
        return list(self._issues)

    def issue_exists(self, title: str) -> bool:
        norm = _norm(title)
        return any(_norm(i.title) == norm for i in self._issues)

    def find_issue(self, title: str) -> "GithubIssue | None":
        norm = _norm(title)
        for issue in self._issues:
            if _norm(issue.title) == norm:
                return issue
        return None

    def create_issue(self, title: str, body: str) -> GithubIssue:
        if self.issue_exists(title):
            raise GithubAdapterError(f"Issue already exists: {title!r}")
        issue = GithubIssue(number=len(self._issues) + 1, title=title, state="open")
        self._issues.append(issue)
        self.created.append(issue)
        return issue


def _norm(title: str) -> str:
    return re.sub(r"\s+", " ", title.lower().strip())
