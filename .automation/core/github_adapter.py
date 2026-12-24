"""GitHub adapter restricted to Codomycel/ValueMapper and permitted operations."""
import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field

_ALLOWED_REPO = "Codomycel/ValueMapper"
_ALLOWED_LABEL = "ai-suggested"
_FINGERPRINT_PREFIX = "<!-- automation-fingerprint:"
_FINGERPRINT_SUFFIX = " -->"
_TASK_MARKER_PREFIX = "<!-- automation-task-id:"
_TASK_MARKER_SUFFIX = " -->"


class GithubAdapterError(Exception):
    pass


@dataclass
class GithubIssue:
    number: int
    title: str
    state: str


@dataclass
class GithubPR:
    number: int
    title: str
    state: str
    url: str
    head_branch: str = ""
    base_branch: str = "main"
    draft: bool = True


def make_fingerprint_marker(fingerprint: str) -> str:
    """Return the HTML comment marker embedded in issue bodies for reconciliation."""
    return f"{_FINGERPRINT_PREFIX}{fingerprint}{_FINGERPRINT_SUFFIX}"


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
        """Return the first open issue whose normalized title matches, or None."""
        norm = _norm(title)
        for issue in self.list_issues():
            if _norm(issue.title) == norm:
                return issue
        return None

    def find_issue_by_fingerprint(self, fingerprint: str) -> "GithubIssue | None":
        """
        Search ALL issue states (open + closed) with pagination for the fingerprint
        marker embedded in the issue body. Returns the first match, or None.
        Title-only matches are not returned here.
        """
        marker = make_fingerprint_marker(fingerprint)
        # Fetch with body, all states, paginated up to 1000
        raw = self._gh(
            "issue", "list",
            "--label", _ALLOWED_LABEL,
            "--state", "all",
            "--json", "number,title,state,body",
            "--limit", "1000",
        )
        items = json.loads(raw or "[]")
        for i in items:
            if marker in (i.get("body") or ""):
                return GithubIssue(number=i["number"], title=i["title"], state=i["state"])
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

    def create_draft_pr(
        self,
        title: str,
        body: str,
        branch: str,
        base_branch: str = "main",
    ) -> "GithubPR":
        """Create a draft pull request. Never targets main/master as head."""
        if branch in ("main", "master"):
            raise GithubAdapterError(f"Cannot create PR with head branch '{branch}'")
        if branch == base_branch:
            raise GithubAdapterError("head and base branches must differ")
        # gh pr create returns a bare URL
        url = self._gh(
            "pr", "create",
            "--draft",
            "--title", title,
            "--body", body,
            "--head", branch,
            "--base", base_branch,
        ).strip()
        # Retrieve structured PR metadata separately (correction 8)
        raw = self._gh(
            "pr", "view", url,
            "--json", "number,title,state,url,headRefName,baseRefName",
        )
        data = json.loads(raw)
        return GithubPR(
            number=data["number"],
            title=data["title"],
            state=data["state"],
            url=data["url"],
            head_branch=data.get("headRefName", branch),
            base_branch=data.get("baseRefName", base_branch),
            draft=True,
        )

    def find_pr_by_task_marker(
        self,
        task_id: str,
        branch: str,
        commit_sha: str | None = None,
    ) -> "GithubPR | None":
        """Find an existing PR by task marker in body, branch, and optionally commit SHA."""
        marker = f"{_TASK_MARKER_PREFIX}{task_id}{_TASK_MARKER_SUFFIX}"
        raw = self._gh(
            "pr", "list",
            "--head", branch,
            "--state", "all",
            "--json", "number,title,state,url,body,headRefName,baseRefName,headRefOid",
            "--limit", "10",
        )
        items = json.loads(raw or "[]")
        for item in items:
            if marker not in (item.get("body") or ""):
                continue
            if item.get("headRefName") != branch:
                continue
            if commit_sha:
                head_oid = item.get("headRefOid", "")
                if not head_oid.startswith(commit_sha[:7]):
                    continue
            return GithubPR(
                number=item["number"],
                title=item["title"],
                state=item["state"],
                url=item.get("url", ""),
                head_branch=item.get("headRefName", branch),
                base_branch=item.get("baseRefName", "main"),
            )
        return None

    def get_remote_main_sha(self, base_branch: str = "main") -> str | None:
        """Return the current HEAD SHA of the remote base branch, or None on error."""
        try:
            raw = self._gh("api", f"repos/{self._REPO}/git/ref/heads/{base_branch}")
            data = json.loads(raw)
            return data["object"]["sha"]
        except (GithubAdapterError, KeyError, json.JSONDecodeError):
            return None


class MockGithubAdapter:
    """Injectable mock for tests — never calls gh CLI.

    existing_issues: list[GithubIssue] for backward-compat (bodies default to '').
    existing_bodies: dict[int, str] mapping issue_number → body text for pre-seeding.
    existing_prs: list[dict] with keys 'pr' (GithubPR) and 'body' (str) for pre-seeded PRs.
    remote_main_sha: str | None — simulated remote HEAD for stale-branch checks.
    """

    def __init__(
        self,
        existing_issues: list = None,
        existing_bodies: dict = None,
        existing_prs: list = None,
        remote_main_sha: str | None = None,
    ):
        self._issues = list(existing_issues or [])
        self._bodies: dict[int, str] = dict(existing_bodies or {})
        self._prs: list[dict] = list(existing_prs or [])  # each: {"pr": GithubPR, "body": str}
        self._remote_main_sha = remote_main_sha
        self.created = []
        self.prs_created: list[dict] = []

    # ── Issue methods (unchanged) ─────────────────────────────────────────────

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

    def find_issue_by_fingerprint(self, fingerprint: str) -> "GithubIssue | None":
        """Search all stored issues (all states) for the fingerprint marker in the body."""
        marker = make_fingerprint_marker(fingerprint)
        for issue in self._issues:
            body = self._bodies.get(issue.number, "")
            if marker in body:
                return issue
        return None

    def get_issue_body(self, number: int) -> str:
        return self._bodies.get(number, "")

    def create_issue(self, title: str, body: str) -> GithubIssue:
        if self.issue_exists(title):
            raise GithubAdapterError(f"Issue already exists: {title!r}")
        issue = GithubIssue(number=len(self._issues) + 1, title=title, state="open")
        self._issues.append(issue)
        self._bodies[issue.number] = body
        self.created.append(issue)
        return issue

    # ── PR methods ────────────────────────────────────────────────────────────

    def create_draft_pr(
        self,
        title: str,
        body: str,
        branch: str,
        base_branch: str = "main",
    ) -> GithubPR:
        if branch in ("main", "master"):
            raise GithubAdapterError(f"Cannot create PR with head branch '{branch}'")
        if branch == base_branch:
            raise GithubAdapterError("head and base branches must differ")
        pr = GithubPR(
            number=200 + len(self._prs),
            title=title,
            state="open",
            url=f"https://github.com/Codomycel/ValueMapper/pull/{200 + len(self._prs)}",
            head_branch=branch,
            base_branch=base_branch,
            draft=True,
        )
        entry = {"pr": pr, "body": body}
        self._prs.append(entry)
        self.prs_created.append(entry)
        return pr

    def find_pr_by_task_marker(
        self,
        task_id: str,
        branch: str,
        commit_sha: str | None = None,
    ) -> "GithubPR | None":
        marker = f"{_TASK_MARKER_PREFIX}{task_id}{_TASK_MARKER_SUFFIX}"
        for entry in self._prs:
            pr: GithubPR = entry["pr"]
            body: str = entry.get("body", "")
            if marker not in body:
                continue
            if pr.head_branch != branch:
                continue
            return pr
        return None

    def get_remote_main_sha(self, base_branch: str = "main") -> str | None:
        return self._remote_main_sha


def _norm(title: str) -> str:
    return re.sub(r"\s+", " ", title.lower().strip())
