"""GitHub adapter restricted to Codomycel/ValueMapper and permitted operations.

Repository model:
- Issues, PRs, candidate branches and CI all live in Codomycel/ValueMapper.
- Every write verifies the allowed GitHub login first (core/github_identity.py).

Issues are labelled with the built-in 'enhancement' label, which is present on all
GitHub repositories by default. No label pre-creation is required.
"""
import json
import re
import shutil
import subprocess
from dataclasses import dataclass, field

from .attribution import attribution
from .emergency import check_stop_today
from .github_identity import (
    ALLOWED_REPO, IdentityError, verify_push_remote, verify_write_identity,
)

_UPSTREAM_REPO = ALLOWED_REPO
_FORK_REPO = _UPSTREAM_REPO  # no separate fork: branches are pushed to the upstream repo
_FORK_OWNER = _FORK_REPO.split("/")[0]
_ALLOWED_REPO = _UPSTREAM_REPO  # backward-compat alias
_ALLOWED_LABEL = "enhancement"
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
    """Real adapter. Issues and PRs target _UPSTREAM_REPO; CI polling targets _FORK_REPO."""

    _REPO = _UPSTREAM_REPO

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

    def _authorize(self) -> None:
        check_stop_today()
        try:
            verify_write_identity()
        except IdentityError as e:
            raise GithubAdapterError(str(e))

    def _gh_api(self, path: str) -> str:
        """Call gh api with a full URL path; does not append --repo."""
        if not shutil.which("gh"):
            raise GithubAdapterError("gh CLI not found on PATH")
        proc = subprocess.run(
            ["gh", "api", path],
            capture_output=True,
            text=True,
            timeout=30,
        )
        if proc.returncode != 0:
            raise GithubAdapterError(f"gh error: {proc.stderr.strip()}")
        return proc.stdout

    def get_branch_actions_runs(self, branch: str, commit_sha: str | None = None) -> list:
        """Return GitHub Actions workflow runs for a branch on the fork repo.

        Used by poll-ci to check CI status without an existing PR. Filters by
        commit_sha (first 7 chars) when provided.
        """
        path = f"repos/{_FORK_REPO}/actions/runs?branch={branch}"
        try:
            raw = self._gh_api(path)
        except GithubAdapterError:
            return []
        data = json.loads(raw or "{}")
        runs = data.get("workflow_runs", [])
        if commit_sha:
            prefix = commit_sha[:7]
            runs = [r for r in runs if r.get("head_sha", "").startswith(prefix)]
        return runs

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

    @staticmethod
    def _refuse_attribution(*texts: str) -> None:
        if any(attribution(text) for text in texts):
            raise GithubAdapterError("Text carries AI attribution")

    def create_issue(self, title: str, body: str) -> GithubIssue:
        if self.issue_exists(title):
            raise GithubAdapterError(f"An issue with a matching title already exists: {title!r}")
        self._refuse_attribution(title, body)
        self._authorize()
        # gh issue create returns the issue URL (e.g. https://github.com/owner/repo/issues/42)
        # --json is not supported by gh issue create; use URL parsing instead.
        url = self._gh(
            "issue", "create",
            "--title", title,
            "--body", body,
            "--label", _ALLOWED_LABEL,
        ).strip()
        m = re.search(r"/issues/(\d+)$", url)
        if not m:
            raise GithubAdapterError(f"gh issue create returned unexpected output: {url!r}")
        return GithubIssue(number=int(m.group(1)), title=title, state="open")

    def create_draft_pr(
        self,
        title: str,
        body: str,
        branch: str,
        base_branch: str = "main",
    ) -> "GithubPR":
        """Create a draft pull request from a pushed branch targeting main."""
        if branch in ("main", "master"):
            raise GithubAdapterError(f"Cannot create PR with head branch '{branch}'")
        if branch == base_branch:
            raise GithubAdapterError("head and base branches must differ")
        self._refuse_attribution(title, body)
        self._authorize()
        head_ref = branch  # same-repository pull request
        # gh pr create returns a bare URL
        url = self._gh(
            "pr", "create",
            "--draft",
            "--title", title,
            "--body", body,
            "--head", head_ref,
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
            # `gh api` rejects --repo, so this must not go through _gh().
            raw = self._gh_api(f"repos/{self._REPO}/git/ref/heads/{base_branch}")
            data = json.loads(raw)
            return data["object"]["sha"]
        except (GithubAdapterError, KeyError, json.JSONDecodeError):
            return None

    def get_pr_reviews(self, pr_number: int) -> list:
        """Return list of review dicts {state, author: {login}, submittedAt} for a PR."""
        raw = self._gh("pr", "view", str(pr_number), "--json", "reviews")
        data = json.loads(raw)
        return data.get("reviews", [])

    def get_pr_check_runs(self, pr_number: int) -> list:
        """Return list of {name, status, conclusion} for a PR's checks."""
        raw = self._gh("pr", "view", str(pr_number), "--json", "statusCheckRollup")
        checks = []
        for c in json.loads(raw or "{}").get("statusCheckRollup") or []:
            if "state" in c:  # legacy commit status
                state = (c.get("state") or "").lower()
                done = state not in ("pending", "expected")
                conclusion = {"error": "failure"}.get(state, state) if done else ""
                name = c.get("context", "?")
            else:
                done = (c.get("status") or "").lower() == "completed"
                conclusion = (c.get("conclusion") or "").lower()
                name = c.get("name", "?")
            checks.append({"name": name, "status": "completed" if done else "in_progress",
                           "conclusion": conclusion})
        return checks

    def get_pr_head_sha(self, pr_number: int) -> str:
        raw = self._gh("pr", "view", str(pr_number), "--json", "headRefOid")
        return json.loads(raw)["headRefOid"]

    def merge_pr(self, pr_number: int, merge_method: str = "merge",
                 head_sha: str | None = None) -> dict:
        """Merge a PR. merge_method must be 'merge', 'squash', or 'rebase'.

        head_sha makes GitHub refuse the merge if the branch moved after the
        approval and CI checks were read.
        """
        if merge_method not in ("merge", "squash", "rebase"):
            raise GithubAdapterError(f"Invalid merge_method: {merge_method!r}")
        self._authorize()
        args = ["pr", "merge", str(pr_number), f"--{merge_method}"]
        if head_sha:
            args += ["--match-head-commit", head_sha]
        self._gh(*args)
        data = json.loads(self._gh("pr", "view", str(pr_number), "--json", "number,state,mergeCommit"))
        return {"number": data["number"], "state": data["state"],
                "sha": (data.get("mergeCommit") or {}).get("oid")}

    def close_issue(self, issue_number: int, comment: str = "") -> bool:
        """Close a GitHub issue. Posts comment first if provided."""
        self._refuse_attribution(comment)
        self._authorize()
        if comment:
            self._gh("issue", "comment", str(issue_number), "--body", comment)
        self._gh("issue", "close", str(issue_number))
        return True

    def push_branch(self, branch_name: str, remote: str = "origin") -> str:
        """Push a local branch to remote. Refuses protected branches."""
        if branch_name in ("main", "master"):
            raise GithubAdapterError(f"Cannot push to protected branch '{branch_name}'")
        self._authorize()
        try:
            verify_push_remote(".", remote)
        except IdentityError as e:
            raise GithubAdapterError(str(e))
        import subprocess as _sp
        proc = _sp.run(
            ["git", "push", remote, branch_name, "--force-with-lease"],
            capture_output=True, text=True, timeout=60,
        )
        if proc.returncode != 0:
            raise GithubAdapterError(f"git push failed: {proc.stderr.strip()}")
        return branch_name


class MockGithubAdapter:
    """Injectable mock for tests — never calls gh CLI.

    existing_issues: list[GithubIssue] for backward-compat (bodies default to '').
    existing_bodies: dict[int, str] mapping issue_number → body text for pre-seeding.
    existing_prs: list[dict] with keys 'pr' (GithubPR) and 'body' (str) for pre-seeded PRs.
    remote_main_sha: str | None — simulated remote HEAD for stale-branch checks.
    reviews: dict[int, list] — pre-seeded PR reviews keyed by pr_number.
    check_runs: dict[int, list] — pre-seeded check runs keyed by pr_number.
    branch_runs: dict[str, list] — pre-seeded action runs keyed by branch name.
    """

    def __init__(
        self,
        existing_issues: list = None,
        existing_bodies: dict = None,
        existing_prs: list = None,
        remote_main_sha: str | None = None,
        reviews: dict = None,
        check_runs: dict = None,
        branch_runs: dict = None,
    ):
        self._issues = list(existing_issues or [])
        self._bodies: dict[int, str] = dict(existing_bodies or {})
        self._reviews: dict[int, list] = dict(reviews or {})
        self._check_runs: dict[int, list] = dict(check_runs or {})
        self._branch_runs: dict[str, list] = dict(branch_runs or {})
        self._merged_prs: list[int] = []
        self._closed_issues: list[int] = []
        self._pushed_branches: list[str] = []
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

    def get_pr_reviews(self, pr_number: int) -> list:
        return list(self._reviews.get(pr_number, []))

    def get_pr_check_runs(self, pr_number: int) -> list:
        return list(self._check_runs.get(pr_number, []))

    def merge_pr(self, pr_number: int, merge_method: str = "merge",
                 head_sha: str | None = None) -> dict:
        if merge_method not in ("merge", "squash", "rebase"):
            raise GithubAdapterError(f"Invalid merge_method: {merge_method!r}")
        self._merged_prs.append(pr_number)
        return {"number": pr_number, "title": "mock", "state": "merged"}

    def close_issue(self, issue_number: int, comment: str = "") -> bool:
        self._closed_issues.append(issue_number)
        return True

    def get_branch_actions_runs(self, branch: str, commit_sha: str | None = None) -> list:
        """Return pre-seeded action runs for a branch, optionally filtered by SHA prefix."""
        runs = list(self._branch_runs.get(branch, []))
        if commit_sha:
            prefix = commit_sha[:7]
            runs = [r for r in runs if r.get("head_sha", "").startswith(prefix)]
        return runs

    def push_branch(self, branch_name: str, remote: str = "origin") -> str:
        if branch_name in ("main", "master"):
            raise GithubAdapterError(f"Cannot push protected branch '{branch_name}'")
        self._pushed_branches.append(branch_name)
        return branch_name


def _norm(title: str) -> str:
    return re.sub(r"\s+", " ", title.lower().strip())
